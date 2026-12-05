"""上下文压缩域 —— agent/compact 的领域逻辑：历史转写、摘要调用、替换与落盘。

压缩语义：用该会话的同一个模型把历史对话总结成一段摘要，把 Agent 的消息
历史整体替换为一条带摘要的 user 消息，再经 session manager 的 sync_agent
覆盖最新快照（恢复语义与逐条落盘一致）。原始消息就此丢弃——所以这是
用户主动触发的、明确的有损操作。
"""
from __future__ import annotations

from typing import Any, cast

from strands.agent.agent import Agent

# 至少要有这么多条消息才值得压缩（连几对问答都凑不齐就是「没得可压」）
MIN_MESSAGES = 6

# 工具块截断的字符数：摘要只需要「发生了什么」，不需要完整参数与输出
_TOOL_ARG_CHARS = 200
_TOOL_OUTPUT_CHARS = 400

SUMMARY_PROMPT = (
    "请把上面的对话历史压缩成一份摘要，供后续对话作为唯一上下文使用。要求：\n"
    "1. 保留用户的最终目标、已做出的关键决定、重要文件路径与代码标识符；\n"
    "2. 保留尚未完成的任务与下一步；\n"
    "3. 条目式书写，语言跟随用户（用户用中文就用中文），总长不超过 600 字；\n"
    "4. 只输出摘要本身，不要开场白。"
)


def history_to_text(messages: list[Any]) -> str:
    """strands Message 列表 → 可读转写（文本全量，工具参数/输出截断）。"""
    lines: list[str] = []
    for msg in messages:
        role = str(msg.get("role", "unknown")) if isinstance(msg, dict) else "unknown"
        content = msg.get("content") or [] if isinstance(msg, dict) else []
        for block in content:
            if not isinstance(block, dict):
                continue
            if isinstance(block.get("text"), str):
                lines.append(f"[{role}] {block['text']}")
            elif isinstance(block.get("toolUse"), dict):
                use = block["toolUse"]
                arg = str(use.get("input"))[:_TOOL_ARG_CHARS]
                lines.append(f"[{role}] 调用工具 {use.get('name')}({arg})")
            elif isinstance(block.get("toolResult"), dict):
                res = block["toolResult"]
                texts = [c.get("text", "") for c in (res.get("content") or []) if isinstance(c, dict)]
                out = "\n".join(t for t in texts if t)[:_TOOL_OUTPUT_CHARS]
                lines.append(f"[{role}] 工具输出（{res.get('status', '')}）：{out}")
    return "\n\n".join(lines)


def summary_message(summary: str) -> dict[str, Any]:
    """摘要 → 替换历史用的那条 user 消息（strands Message 形状）。"""
    text = f"[上下文压缩] 以下是此前对话的摘要，原始消息已按用户要求丢弃。\n\n{summary}"
    return {"role": "user", "content": [{"text": text}]}


async def summarize(model: Any, messages: list[Any]) -> str:
    """用同一模型对历史做一次独立摘要调用（临时 Agent，不落任何会话状态）。"""
    burner = Agent(model=model, messages=list(messages), callback_handler=None)
    result = await burner.invoke_async(SUMMARY_PROMPT)
    message = getattr(result, "message", None) or {}
    blocks = message.get("content") or []
    texts = [b.get("text", "") for b in blocks if isinstance(b, dict) and isinstance(b.get("text"), str)]
    summary = "\n".join(t for t in texts if t).strip()
    if not summary:
        raise ValueError("模型没有返回摘要文本")
    return summary


def apply(agent: Agent, summary: str) -> tuple[int, int]:
    """把会话历史替换为摘要消息并覆盖磁盘快照 → (before, after)。

    SnapshotSessionManager 的快照是整体捕获（append_message 是 no-op），改完
    messages 必须显式 sync_agent 覆盖 snapshot_latest，否则重连后恢复旧历史。
    """
    before = len(agent.messages)
    agent.messages[:] = cast(Any, [summary_message(summary)])
    manager = getattr(agent, "_session_manager", None)
    sync = getattr(manager, "sync_agent", None)
    if callable(sync):
        sync(agent)
    return before, len(agent.messages)
