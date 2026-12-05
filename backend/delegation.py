"""主 Bot 的调度工具 —— 把队友 Bot 暴露成 list_bots / delegate_to_bot / assign_tasks。

工具本身不碰模型/文件：执行一个队友任务由调用方注入 `runner(profile, task)`，
这样 runtime 可以决定怎么建 Agent、是否落盘、何时 shutdown。
"""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from strands import tool

from botconfig import BotProfile

Runner = Callable[[BotProfile, str], Awaitable[str]]

MAX_TASKS = 8
MAX_RESULT_CHARS = 24_000
MAX_TASK_CHARS = 20_000
DELEGATE_TIMEOUT = 240


def _clip(text: str, limit: int = MAX_RESULT_CHARS) -> str:
    text = text.strip()
    return text if len(text) <= limit else f"{text[:limit]}\n…（已截断）"


def _find(roster: tuple[BotProfile, ...], name: str) -> BotProfile | None:
    target = name.strip()
    for profile in roster:
        if profile.name == target:
            return profile
    return None


def _names(roster: tuple[BotProfile, ...]) -> str:
    return "、".join(p.name for p in roster) or "（无）"


def make_tools(roster: tuple[BotProfile, ...], runner: Runner) -> list[Any]:
    """只把「其他 Bot」暴露给主 Bot；空名单时也保留 list_bots 便于模型确认。"""

    @tool(name="list_bots", description="列出可以被你调度的其他 Bot（名字、职责、Skills/MCP 数量）。")
    async def list_bots() -> str:
        """List available teammate bots."""
        if not roster:
            return "当前没有可调度的其他 Bot。"
        lines = ["可调度的 Bot："]
        for p in roster:
            role = p.instructions.replace("\n", " ").strip() or "（未设置职责）"
            lines.append(
                f"- {p.name}：{role[:240]}（skills {len(p.skills)} / mcp {len(p.mcp_servers)}）"
            )
        return "\n".join(lines)

    @tool(
        name="delegate_to_bot",
        description=(
            "把一个子任务交给指定 Bot 独立完成，返回它的最终文本。"
            "适合需要另一个角色的专业判断或并行探索；task 要写清目标、输入和期望输出。"
        ),
    )
    async def delegate_to_bot(bot: str, task: str) -> str:
        """Delegate one task to a teammate bot by name."""
        target = _find(roster, bot)
        if target is None:
            return f"找不到 Bot「{bot}」。可调度：{_names(roster)}"
        task = task.strip()
        if not task:
            return "task 不能为空"
        if len(task) > MAX_TASK_CHARS:
            return f"task 过长（上限 {MAX_TASK_CHARS} 字符）"
        try:
            result = await asyncio.wait_for(runner(target, task), timeout=DELEGATE_TIMEOUT)
        except TimeoutError:
            return f"Bot「{target.name}」超过 {DELEGATE_TIMEOUT}s 未完成。"
        except Exception as exc:  # noqa: BLE001 —— 子任务失败不能拖垮主 Bot 这一轮
            return f"Bot「{target.name}」执行失败：{exc}"
        return _clip(result)

    @tool(
        name="assign_tasks",
        description=(
            "把多个子任务并行分给不同 Bot。参数 tasks 是 JSON 数组，每项形如 "
            '{"bot":"Builder","task":"...","label":"可选短标签"}。返回每个 Bot 的结果。'
        ),
    )
    async def assign_tasks(tasks: list[dict[str, str]]) -> str:
        """Assign multiple tasks to teammate bots in parallel."""
        if not isinstance(tasks, list) or not tasks:
            return "tasks 必须是非空数组"
        if len(tasks) > MAX_TASKS:
            return f"一次最多分配 {MAX_TASKS} 个任务（收到 {len(tasks)}）"
        sem = asyncio.Semaphore(4)

        async def one(index: int, item: Any) -> str:
            if not isinstance(item, dict):
                return f"[{index + 1}] 无效任务：{item!r}"
            name = str(item.get("bot") or "").strip()
            task = str(item.get("task") or "").strip()
            label = str(item.get("label") or "").strip()
            target = _find(roster, name)
            if target is None:
                return f"[{index + 1}] 找不到 Bot「{name}」。可调度：{_names(roster)}"
            if not task:
                return f"[{index + 1}] {target.name} 的 task 为空"
            if len(task) > MAX_TASK_CHARS:
                return f"[{index + 1}] {target.name} 的 task 过长"
            async with sem:
                try:
                    result = await asyncio.wait_for(runner(target, task), timeout=DELEGATE_TIMEOUT)
                except TimeoutError:
                    return f"[{index + 1}] {target.name} 超过 {DELEGATE_TIMEOUT}s 未完成。"
                except Exception as exc:  # noqa: BLE001
                    return f"[{index + 1}] {target.name} 执行失败：{exc}"
            title = f"{label} · {target.name}" if label else target.name
            return f"### {title}\n{_clip(result, 8000)}"

        results = await asyncio.gather(*(one(i, item) for i, item in enumerate(tasks)))
        return _clip("\n\n".join(results))

    return [list_bots, delegate_to_bot, assign_tasks]

