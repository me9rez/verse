"""主 Bot 调度工具的离线单测：名单、单任务、并行分配、错误不拖垮主轮。"""
from __future__ import annotations

import asyncio
from typing import Any

import delegation
from botconfig import BotProfile


async def fake_runner(profile: BotProfile, task: str) -> str:
    return f"{profile.name} 完成：{task}"


def tools() -> dict[str, Any]:
    roster = (
        BotProfile(name="Builder", instructions="负责改代码"),
        BotProfile(name="Reviewer", instructions="负责审查"),
    )
    return {t.tool_name: t for t in delegation.make_tools(roster, fake_runner)}


def test_列出可调度Bot() -> None:
    result = asyncio.run(tools()["list_bots"]())
    assert "Builder" in result and "Reviewer" in result
    assert "负责改代码" in result


def test_委派单个任务() -> None:
    result = asyncio.run(tools()["delegate_to_bot"](bot="Builder", task="写一个测试"))
    assert result == "Builder 完成：写一个测试"


def test_委派未知Bot返回可用名单() -> None:
    result = asyncio.run(tools()["delegate_to_bot"](bot="Ghost", task="x"))
    assert "找不到" in result and "Builder" in result


def test_并行分配任务() -> None:
    result = asyncio.run(tools()["assign_tasks"](tasks=[
        {"bot": "Builder", "task": "写代码", "label": "实现"},
        {"bot": "Reviewer", "task": "审代码", "label": "审查"},
    ]))
    assert "Builder 完成：写代码" in result
    assert "Reviewer 完成：审代码" in result
    assert "实现" in result and "审查" in result


def test_空名单也有list_bots() -> None:
    only = delegation.make_tools((), fake_runner)
    result = asyncio.run({t.tool_name: t for t in only}["list_bots"]())
    assert "没有可调度" in result
