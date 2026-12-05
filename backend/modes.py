"""会话模式域（plan / execute）—— 纯函数，收参数不读全局。

Strands harness 没有 Agent Framework 的 AgentModeProvider，所以模式改成「每轮往用户消息前
注入一段指令」：语义仍是「下一轮生效、按会话隔离」，协议（mode/get·set）完全不变。
plan 是默认（先规划、等确认），execute 才动手。
"""
from __future__ import annotations

VALID_MODES = ("plan", "execute")

PLAN_INSTRUCTION = (
    "【当前模式 plan】先理解需求、给出可执行的计划并在需要时向用户确认；"
    "除非用户明确说「执行 / 开始做」，不要修改文件或调用有副作用的工具。"
)
EXECUTE_INSTRUCTION = (
    "【当前模式 execute】直接动手完成任务；需要时调用工具，结束后简要汇报改动与验证结果。"
)


def is_valid(mode: str) -> bool:
    return mode in VALID_MODES


def instruction(mode: str, changed: bool = False) -> str:
    """该轮要注入的模式指令；changed=True 时带上一次性的变更提示（同旧版 notify 语义）。"""
    text = EXECUTE_INSTRUCTION if mode == "execute" else PLAN_INSTRUCTION
    return f"[Mode changed] {text}" if changed else text


def with_instruction(prompt: str, mode: str, changed: bool = False) -> str:
    """用户输入 + 模式指令（指令在前，保持用户原话原样）。"""
    return f"{instruction(mode, changed)}\n\n{prompt}"
