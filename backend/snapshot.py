"""会话快照 → UI 轮次的只读解析（session/messages RPC 的存储端）。

快照是 strands SessionManager 的 jsonl（每行一条 message），contents 里有
text / function_call / function_result / data（图片 data URI）四类块。
解析为前端 Turn 形状：工具卡恢复为 status=ok（快照只留终态，没有 running），
时间戳由前端用会话 updatedAt 兜底（快照行本身无时间）。只读，不改盘。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def snapshot_path(history_dir: Path, sid: str) -> Path:
    return history_dir / f"{sid}.jsonl"


def _arg_summary(arguments: str) -> str:
    """工具参数单行摘要：取第一个字符串值，兜底截断 JSON。"""
    try:
        obj = json.loads(arguments)
    except (ValueError, TypeError):
        return (arguments or "")[:80]
    if isinstance(obj, dict):
        for v in obj.values():
            if isinstance(v, str):
                return v[:80]
        return json.dumps(obj, ensure_ascii=False)[:80]
    return str(obj)[:80]


_TODO_STATUSES = {"pending", "in_progress", "completed"}


def _todo_list(arguments: str) -> list[dict[str, str]]:
    """从 todo_write 的参数里恢复结构化清单（快照只给 arguments 字符串）。"""
    try:
        obj = json.loads(arguments)
    except (ValueError, TypeError):
        return []
    raw = obj.get("todos") if isinstance(obj, dict) else None
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        content = str(item.get("content") or "").strip()
        if not content:
            continue
        status = str(item.get("status") or "pending")
        out.append({
            "content": content,
            "activeForm": str(item.get("activeForm") or ""),
            "status": status if status in _TODO_STATUSES else "pending",
        })
    return out


def load_turns(history_dir: Path, sid: str) -> list[dict[str, Any]] | None:
    """sid 的快照不存在 → None（调用方可回退空）；存在 → UI turn 列表。"""
    path = snapshot_path(history_dir, sid)
    if not sid or not path.is_file():
        return None
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None

    # 第一遍：解析全部消息 + 全局收集 function_call / function_result
    # （call 与 result 常分属相邻两条消息，必须跨行配对）
    msgs: list[tuple[int, dict[str, Any]]] = []
    callmap: dict[str, dict[str, Any]] = {}
    resultmap: dict[str, str] = {}
    for i, line in enumerate(lines):
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        contents = msg.get("contents")
        if not isinstance(contents, list):
            continue
        if msg.get("role") not in ("user", "assistant"):
            continue
        msgs.append((i, msg))
        for c in contents:
            if not isinstance(c, dict):
                continue
            ct = c.get("type")
            if ct == "function_call":
                cid = str(c.get("call_id") or f"call-{len(callmap)}")
                raw_args = str(c.get("arguments") or "")
                callmap[cid] = {
                    "id": cid,
                    "name": str(c.get("name") or ""),
                    "arg": _arg_summary(raw_args),
                    "output": "",
                    "status": "ok",
                    "todos": _todo_list(raw_args),
                }
            elif ct == "function_result":
                resultmap[str(c.get("call_id") or "")] = str(c.get("result") or "")

    # 第二遍：按消息组装 UI turn，工具输出从全局 resultmap 回填
    turns: list[dict[str, Any]] = []
    for i, msg in msgs:
        texts: list[str] = []
        images: list[dict[str, str]] = []
        tools: list[dict[str, Any]] = []
        todos: list[dict[str, str]] = []
        todo_seen = False
        for c in msg.get("contents") or []:
            if not isinstance(c, dict):
                continue
            ct = c.get("type")
            if ct == "text":
                texts.append(str(c.get("text") or ""))
            elif ct == "data":
                uri = str(c.get("uri") or "")
                head, _, b64 = uri.partition(",")
                mt = head[5:].split(";", 1)[0] or "image/png"
                if b64:
                    images.append({"media_type": mt, "data": b64})
            elif ct == "function_call":
                call = callmap.get(str(c.get("call_id") or ""))
                if call is not None:
                    out = dict(call)
                    out["output"] = resultmap.get(call["id"], "")[:4000]
                    out.pop("todos", None)   # 工具卡不需要参数；todo 单独挂到 turn
                    tools.append(out)
                    if call["name"] == "todo_write":
                        todos = list(call.get("todos") or [])
                        todo_seen = True
        text = "\n\n".join(t for t in texts if t)
        if not text and not images and not tools:
            continue   # 空消息不进 UI
        turns.append({
            "id": str(msg.get("message_id") or f"m{i}"),
            "role": msg["role"],
            "text": text,
            "images": images,
            "thinking": [],
            "tools": tools,
            "todos": todos if todo_seen else [],
            "at": 0,   # 快照无时间戳，前端用会话 updatedAt 兜底
        })
    return turns
