"""会话域的方法实现 —— session/configure（Bot 角色 / Skills / MCP）· session/messages。"""
from __future__ import annotations

import logging
from typing import Any

import bootstrap
import botconfig
import rpc_protocol
import runtime
import snapshot
from rpc_protocol import Conn

log = logging.getLogger("verse-agent-rpc")


async def h_session_configure(conn: Conn, rid: Any, params: dict) -> None:
    """按会话配置 Bot：角色指令 + Skills + MCP servers。

    params: {session: str, instructions?: str, skills?: [...], mcp_servers?: {...},
             is_main?: bool, bots?: [...], model?: str, effort?: str}
      - 三者都为空且不是主 Bot = 清空（回到默认 harness 指令，无 skills / MCP）；
      - skills 只接受内联 name/description/instructions（不读客户端路径）；
      - mcp_servers 用标准 mcpServers 配置（stdio command 或 HTTP url）；
      - is_main=true 时开放 list_bots / delegate_to_bot / assign_tasks；
        bots 是「其他 Bot」的档案（名字 + 角色 + Skills + MCP），最多 20 个；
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
            params.get("is_main", False),
            params.get("bots"),
            params.get("model", ""),
            params.get("effort", ""),
            params.get("workspace", ""),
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
        "is_main": config.is_main,
        "bots": len(config.roster),
        "model": config.model,
        "effort": config.effort,
    })


async def h_session_messages(conn: Conn, rid: Any, params: dict) -> None:
    """读取会话快照 → UI 轮次（session/messages）。

    params: {session: <serverSid>}。快照 jsonl 在 history/<sid>.jsonl，
    解析为前端 Turn 形状（text/images/tools，thinking 不落快照恒为空）。
    文件不存在 → ok+空列表（新会话合法状态），sid 缺失 → -32602。
    """
    sid = str(params.get("session") or params.get("sid") or "").strip()
    if not sid:
        await conn.fail(rid, rpc_protocol.INVALID_PARAMS, "params.session 必填（serverSid）")
        return
    turns = snapshot.load_turns(bootstrap.HISTORY_DIR, sid)
    await conn.reply(rid, {"ok": True, "sid": sid, "turns": turns if turns is not None else []})
