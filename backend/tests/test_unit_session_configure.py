"""session/configure 离线单测：Bot 角色 / Skills / MCP 的校验、写入、Agent 失效语义。"""
from __future__ import annotations

import asyncio
from typing import Any, cast

import methods_session
import rpc_protocol
import runtime


class FakeConn:
    def __init__(self) -> None:
        self.replies: list[tuple[Any, dict]] = []
        self.fails: list[tuple[Any, int, str]] = []

    async def reply(self, rid: Any, result: dict) -> None:
        self.replies.append((rid, result))

    async def fail(self, rid: Any, code: int, message: str) -> None:
        self.fails.append((rid, code, message))


def call(params: dict) -> FakeConn:
    conn = FakeConn()
    asyncio.run(methods_session.h_session_configure(cast(Any, conn), 7, params))
    return conn


def test_空session被拒() -> None:
    conn = call({"instructions": "x"})
    assert not conn.replies
    assert conn.fails[0][1] == rpc_protocol.INVALID_PARAMS


def test_非字符串指令被拒() -> None:
    conn = call({"session": "cfg-1", "instructions": 123})
    assert not conn.replies
    assert conn.fails[0][1] == rpc_protocol.INVALID_PARAMS


def test_超长指令被拒() -> None:
    conn = call({"session": "cfg-2", "instructions": "x" * 4001})
    assert not conn.replies
    assert "过长" in conn.fails[0][2]


def test_主Bot保存队友名单() -> None:
    sid = "cfg-main"
    runtime.RT.configs.pop(sid, None)
    try:
        conn = call({
            "session": sid,
            "instructions": "你是 Chief of staff。",
            "is_main": True,
            "model": "main/model",
            "effort": "low",
            "bots": [
                {"name": "Builder", "instructions": "负责改代码", "model": "fast/model", "effort": "high"},
                {"name": "Reviewer", "instructions": "负责审查"},
            ],
        })
        result = conn.replies[0][1]
        assert result["is_main"] is True and result["bots"] == 2
        assert result["model"] == "main/model" and result["effort"] == "low"
        cfg = runtime.RT.configs[sid]
        assert [p.name for p in cfg.roster] == ["Builder", "Reviewer"]
        assert cfg.roster[0].model == "fast/model" and cfg.roster[0].effort == "high"
    finally:
        runtime.RT.configs.pop(sid, None)
        runtime.RT.agents.pop(sid, None)


def test_写入后丢弃该会话Agent_同值不重复重建() -> None:
    sid = "cfg-3"
    runtime.RT.configs.pop(sid, None)
    runtime.RT.agents[sid] = object()
    try:
        conn = call({
            "session": sid,
            "instructions": "  你是 Reviewer，先看测试再改代码。  ",
            "skills": [{"name": "review", "description": "审代码", "instructions": "先看测试。"}],
            "mcp_servers": {"fs": {"command": "npx", "args": ["-y", "server-filesystem"]}},
        })
        result = conn.replies[0][1]
        assert result["configured"] is True
        assert result["changed"] is True
        assert (result["skills"], result["mcp_servers"]) == (1, 1)
        cfg = runtime.RT.configs[sid]
        assert cfg.instructions == "你是 Reviewer，先看测试再改代码。"
        assert cfg.skills[0].name == "review"
        assert cfg.mcp_servers["fs"]["command"] == "npx"
        assert sid not in runtime.RT.agents, "配置变化必须丢弃旧 Agent"

        runtime.RT.agents[sid] = object()
        conn2 = call({
            "session": sid,
            "instructions": "你是 Reviewer，先看测试再改代码。",
            "skills": [{"name": "review", "description": "审代码", "instructions": "先看测试。"}],
            "mcp_servers": {"fs": {"command": "npx", "args": ["-y", "server-filesystem"]}},
        })
        assert conn2.replies[0][1]["changed"] is False
        assert sid in runtime.RT.agents, "同值不应无意义地丢掉 Agent"
    finally:
        runtime.RT.configs.pop(sid, None)
        runtime.RT.agents.pop(sid, None)


def test_空配置清空() -> None:
    sid = "cfg-4"
    runtime.RT.configs[sid] = runtime.get_bot_config(sid)
    # 直接塞一个非空配置
    from botconfig import BotConfig
    runtime.RT.configs[sid] = BotConfig(instructions="旧角色")
    try:
        conn = call({"session": sid, "instructions": "", "skills": [], "mcp_servers": {}})
        assert conn.replies[0][1]["configured"] is False
        assert conn.replies[0][1]["changed"] is True
        assert sid not in runtime.RT.configs
    finally:
        runtime.RT.configs.pop(sid, None)


def test_非法skill名字被拒() -> None:
    conn = call({
        "session": "cfg-5",
        "skills": [{"name": "Bad Name", "description": "", "instructions": "x"}],
    })
    assert not conn.replies
    assert "kebab" in conn.fails[0][2] or "小写" in conn.fails[0][2]


def test_mcp必须二选一且不能带未知字段() -> None:
    conn = call({"session": "cfg-6", "mcp_servers": {"a": {}}})
    assert not conn.replies
    assert "command" in conn.fails[0][2]

    conn2 = call({
        "session": "cfg-6",
        "mcp_servers": {"a": {"command": "x", "url": "http://x", "evil": True}},
    })
    assert not conn2.replies
    assert "未知字段" in conn2.fails[0][2]
