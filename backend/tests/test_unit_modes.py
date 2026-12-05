"""模式指令离线单测 —— plan/execute 的措辞与注入形状（替代框架 AgentModeProvider 的那层）。

语义靠测试钉死：默认 plan 不许动文件、execute 才动手；changed 只影响这一轮的提示前缀。
"""
from __future__ import annotations

import modes


def test_合法性():
    assert modes.is_valid("plan") and modes.is_valid("execute")
    assert not modes.is_valid("") and not modes.is_valid("fly")


def test_指令区分plan与execute():
    assert "plan" in modes.instruction("plan") and "不要修改文件" in modes.instruction("plan")
    assert "execute" in modes.instruction("execute") and "直接动手" in modes.instruction("execute")
    assert modes.instruction("plan", changed=True).startswith("[Mode changed] "), "变更提示只在变了的那轮出现"


def test_注入不改用户原话():
    prompt = "把这个函数改快一点"
    out = modes.with_instruction(prompt, "execute")
    assert out.endswith(prompt), "用户原话必须原样保留在末尾"
    assert modes.with_instruction(prompt, "plan", changed=True).count("[Mode changed]") == 1
