"""会话域的方法实现 —— session/configure（Bot 角色 / Skills / MCP）。"""
from __future__ import annotations

import logging
from typing import Any

import botconfig
import rpc_protocol
import runtime
from rpc_protocol import Conn

log = logging.getLogger("verse-agent-rpc")


async def h_session_configure(conn: Conn, rid: Any, params: dict) -> None:
    """按会话配置 Bot：角色指令 + Skills + MCP servers。

    params: {session: str, instructions?: str, skills?: [...], mcp_servers?: {...}}
      - 三者都为空 = 清空（回到默认 harness 指令，无 skills / MCP）；
      - skills 只接受内联 name/description/instructions（不读客户端路径）；
      - mcp_servers 用标准 mcpServers 配置（stdio command 或 HTTP url）；
      - 有变化时 runtime 丢弃该会话 Agent（并 shutdown 旧 MCP 子进程），
        下一轮按新配置重建；磁盘历史不动。
    """
    sid = str(params.get("session") or "").strip()
    if not sid:
        await conn.fail(rid, rpc_protocol.INVALID_PARAMS, "params.session 必须是非空字符串")
        return
    try:
        config = botconfig.normalize_config(
            params.get("instructions", ""),
            params.get("skills"),
            params.get("mcp_servers"),
        )
    except (TypeError, ValueError) as exc:
        await conn.fail(rid, rpc_protocol.INVALID_PARAMS, str(exc))
        return
    changed = runtime.set_bot_config(sid, config)
    log.info(
        "会话 %s Bot 配置%s（指令 %d 字 / skills %d / mcp %d）",
        sid, "更新" if changed else "未变",
        len(config.instructions), len(config.skills), len(config.mcp_servers),
    )
    await conn.reply(rid, {
        "session": sid,
        "configured": config.configured,
        "changed": changed,
        "length": len(config.instructions),
        "skills": len(config.skills),
        "mcp_servers": len(config.mcp_servers),
    })
