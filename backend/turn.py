"""轮次执行域 —— 跑一轮 harness，把 Strands 流事件转成协议事件。

事件映射（按实跑探针校准）：
  - 正文增量：{"data": str}（TextStreamEvent）
  - 思考增量：{"reasoningText": str, "reasoning": True}（ReasoningTextStreamEvent）
  - 工具参数：{"type": "tool_use_stream", "current_tool_use": {toolUseId,name,input}}
    input 是增量拼接的 JSON 字符串；解析成功（≈ 参数收完）才发 tool_start（带完整 params）。
  - 工具结果：{"message": {"role":"user","content":[{"toolResult":{...}}]}}（ToolResultMessageEvent）
    → tool_line + tool_end；本轮没发过 tool_start 的（零参数工具）先补一条。
  - 模型消息：{"message": {"role":"assistant",...}} → thinking_end
  - 终态：{"result": AgentResult}（AgentResultEvent）→ 文本兜底 + usage 映射。

图片与模式在发送前拼进这一轮的输入；会话事实源（Agent 历史/快照）不在这里改写。
"""
from __future__ import annotations

import base64
import json
import logging
from typing import Any

import bootstrap
import harness
import images as images_domain
import modes
import runtime
import thinking
from rpc_protocol import Conn

log = logging.getLogger("verse-agent-rpc")

MAX_RUN_SECONDS = 300   # 单轮上限；超时由调用方转成 -32000 的中文超时错误

# Strands Usage（驼峰）→ 前端状态栏吃的 usage 键（协议只加不改，键名沿用 agent-framework 时期）
_USAGE_KEYS = {
    "inputTokens": "input_token_count",
    "outputTokens": "output_token_count",
    "totalTokens": "total_token_count",
    "cacheReadInputTokens": "cache_read_input_token_count",
    "cacheWriteInputTokens": "cache_creation_input_token_count",
}


def usage_view(usage: Any) -> dict[str, int] | None:
    """Strands Usage → 前端 usage（全零/缺失返回 None，与旧版空 usage 等效）。"""
    if not isinstance(usage, dict):
        return None
    view = {dst: int(usage.get(src) or 0) for src, dst in _USAGE_KEYS.items()}
    return view if any(view.values()) else None


def _content_text(content: Any) -> str:
    """工具结果的 content 块列表 → 一行文本（未知块给占位符，不丢信息也不炸）。"""
    if isinstance(content, str):
        return content
    parts: list[str] = []
    for block in content or []:
        if not isinstance(block, dict):
            parts.append(str(block))
        elif "text" in block:
            parts.append(str(block["text"]))
        elif "json" in block:
            parts.append(json.dumps(block["json"], ensure_ascii=False))
        elif "image" in block:
            parts.append("[image]")
        elif "document" in block:
            parts.append("[document]")
        else:
            parts.append(json.dumps(block, ensure_ascii=False)[:500])
    return "\n".join(p for p in parts if p)


def _result_text(result: Any) -> str:
    """AgentResult → 纯文本（事件里一个正文增量都没有时的兜底）。"""
    try:
        return str(result).rstrip("\n")
    except Exception:  # noqa: BLE001 —— 兜底路径不值得让整轮失败
        return ""


class EventMapper:
    """Strands 流事件 → 协议事件（纯状态机，不碰连接/文件，离线可测）。"""

    def __init__(self) -> None:
        self._answer: list[str] = []
        self._tools: dict[str, dict[str, Any]] = {}   # call_id → {name, args, started}
        self._usage: dict[str, int] | None = None
        self._final_text = ""

    # ── 对外结果 ───────────────────────────────────────────────
    @property
    def text(self) -> str:
        return "".join(self._answer) or self._final_text

    @property
    def usage(self) -> dict[str, int] | None:
        return self._usage

    # ── 事件入口 ───────────────────────────────────────────────
    def feed(self, ev: dict[str, Any]) -> list[dict[str, Any]]:
        data = ev.get("data")
        if isinstance(data, str):                       # TextStreamEvent
            if not data:
                return []
            self._answer.append(data)
            return [{"type": "answer_delta", "text": data}]

        if ev.get("reasoning") and isinstance(ev.get("reasoningText"), str):   # ReasoningTextStreamEvent
            text = ev["reasoningText"]
            return [{"type": "thinking_delta", "text": text}] if text else []

        etype = ev.get("type")
        if etype == "tool_use_stream":                  # 工具参数增量
            return self._on_tool_use(ev.get("current_tool_use") or {})
        if etype == "tool_stream":                      # 工具自己吐的流式输出
            return self._on_tool_stream(ev.get("tool_stream_event") or {})
        if etype == "tool_result":                      # 某些路径直接给 ToolResultEvent
            return self._on_tool_result(ev.get("tool_result") or {})

        message = ev.get("message")
        if isinstance(message, dict):                   # ModelMessageEvent / ToolResultMessageEvent
            if message.get("role") == "assistant":
                out = self._starts_from_message(message)
                out.append({"type": "thinking_end"})
                return out
            return self._results_from_message(message)

        result = ev.get("result")
        if result is not None and not isinstance(result, dict):   # AgentResultEvent
            self._capture_result(result)
        return []

    # ── 工具 ──────────────────────────────────────────────────
    def _start(self, call_id: str, params: dict[str, Any]) -> list[dict[str, Any]]:
        entry = self._tools.setdefault(call_id, {"name": "", "args": "", "started": False})
        if entry["started"]:
            return []
        entry["started"] = True
        name = entry["name"] or "tool"
        first = next((v for v in params.values() if isinstance(v, str)), "")
        arg = f"{name} {first}" if first else name
        return [{"type": "tool_start", "id": call_id, "name": name, "arg": arg[:120], "params": params}]

    def _on_tool_use(self, current: dict[str, Any]) -> list[dict[str, Any]]:
        call_id = str(current.get("toolUseId") or "")
        if not call_id:
            return []
        entry = self._tools.setdefault(call_id, {"name": "", "args": "", "started": False})
        if current.get("name"):
            entry["name"] = str(current["name"])
        raw = current.get("input")
        if isinstance(raw, dict):
            return self._start(call_id, raw)
        if isinstance(raw, str):
            entry["args"] = raw
        if not entry["args"]:
            # 零参数工具没有 input 分片：等 assistant 消息落地时再补 tool_start
            return []
        try:
            params = json.loads(entry["args"])
        except (TypeError, ValueError):
            return []                                   # 还是半截 JSON，继续等
        if not isinstance(params, dict):
            params = {"value": params}
        return self._start(call_id, params)

    def _starts_from_message(self, message: dict[str, Any]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for block in message.get("content") or []:
            tool_use = block.get("toolUse") if isinstance(block, dict) else None
            if not isinstance(tool_use, dict):
                continue
            call_id = str(tool_use.get("toolUseId") or "")
            if not call_id:
                continue
            entry = self._tools.setdefault(call_id, {"name": "", "args": "", "started": False})
            if tool_use.get("name"):
                entry["name"] = str(tool_use["name"])
            params = tool_use.get("input")
            out.extend(self._start(call_id, params if isinstance(params, dict) else {}))
        return out

    def _on_tool_stream(self, data: dict[str, Any]) -> list[dict[str, Any]]:
        tool_use = data.get("tool_use") or {}
        call_id = str(tool_use.get("toolUseId") or "")
        text = data.get("data")
        text = text if isinstance(text, str) else json.dumps(text, ensure_ascii=False)
        return [{"type": "tool_line", "id": call_id, "text": text[:4000]}] if call_id and text else []

    def _on_tool_result(self, tool_result: dict[str, Any]) -> list[dict[str, Any]]:
        call_id = str(tool_result.get("toolUseId") or "")
        if not call_id:
            return []
        out = self._start(call_id, {})
        text = _content_text(tool_result.get("content"))
        if text:
            out.append({"type": "tool_line", "id": call_id, "text": text[:4000]})
        status = "ok" if tool_result.get("status") == "success" else "error"
        out.append({"type": "tool_end", "id": call_id, "status": status})
        return out

    def _results_from_message(self, message: dict[str, Any]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for block in message.get("content") or []:
            tool_result = block.get("toolResult") if isinstance(block, dict) else None
            if isinstance(tool_result, dict):
                out.extend(self._on_tool_result(tool_result))
        return out

    # ── 终态 ──────────────────────────────────────────────────
    def _capture_result(self, result: Any) -> None:
        self._final_text = _result_text(result)
        metrics = getattr(result, "metrics", None)
        invocations = getattr(metrics, "agent_invocations", None) or []
        if invocations:
            self._usage = usage_view(getattr(invocations[-1], "usage", None))


def _apply_model_params(agent: Any) -> None:
    """把本轮思考档位 / 输出预留写进模型请求参数（等价旧版 run options，下一轮生效）。"""
    cfg, provider, model_ref = bootstrap.CFG, runtime.RT.provider, runtime.RT.model
    params = dict(thinking.run_options(cfg, provider, model_ref, runtime.RT.effort) or {})
    budget = harness.context_budget(cfg["models"].get(model_ref) or {})
    max_out = int(budget.get("max_output_tokens") or 0)
    if max_out > 0:
        pdef = cfg["providers"].get(provider) or {}
        key = "max_output_tokens" if str(pdef.get("type", "openai")).lower() == "openai_responses" else "max_tokens"
        params[key] = max_out
    if params:
        agent.model.update_config(params=params)


async def stream_turn(conn: Conn, session: str, prompt: str,
                      images: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """跑一轮 harness，把 Strands 流事件转成协议事件。返回 result 对象。"""
    agent = runtime.agent_for(session)
    _apply_model_params(agent)

    async def emit(ev: dict[str, Any]) -> None:
        await conn.event(session, ev)

    images_omitted = (len(images)
                      if images and not images_domain.accepts(bootstrap.CFG, runtime.RT.model) else 0)
    # 模式指令拼进这一轮的用户输入（plan/execute 的下一轮生效语义）
    text = modes.with_instruction(prompt, runtime.get_mode(session), runtime.take_mode_notice(session))
    if images:
        # 多模态：文本 + 图片内容块（Strands ContentBlock），编码交给端点
        contents: list[Any] = [{"text": text}]
        contents += [
            {"image": {"format": img["media_type"].split("/", 1)[-1],
                       "source": {"bytes": base64.b64decode(img["data"])}}}
            for img in images
        ]
        turn_input: Any = contents
    else:
        turn_input = text

    mapper = EventMapper()
    async for ev in agent.stream_async(turn_input):
        for out_ev in mapper.feed(ev):
            await emit(out_ev)

    return {
        "ok": True,
        "text": mapper.text,
        "usage": mapper.usage,
        # 本轮请求中被降级为文本占位符的图片数（支持图片的模型恒缺省——协议只加不改）
        **({"images_omitted": images_omitted} if images_omitted else {}),
    }
