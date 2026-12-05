"""会话模式域的方法实现 —— mode/get · mode/set（plan/execute，按会话隔离）。

模式现在是指令级切换（Strands harness 没有 AgentModeProvider）：值存在 runtime.RT.modes，
下一轮由 turn 往用户消息前注入一段模式指令；changed=true 时那一轮额外带 [Mode changed]。
依赖服务端会话状态复用（runtime.RT），进程重启后回到 config 的 default_mode。
"""
from __future__ import annotations

import logging
from typing import Any

import rpc_protocol
import runtime
from config import ConfigError
from rpc_protocol import Conn

log = logging.getLogger("verse-agent-rpc")


async def h_mode_get(conn: Conn, rid: Any, params: dict) -> None:
    sid = str(params.get("session") or "")
    try:
        runtime.ensure_agent()
    except ConfigError as e:
        await conn.fail(rid, rpc_protocol.RUN_FAILED, str(e))
        return
    await conn.reply(rid, {"session": sid, "mode": runtime.get_mode(sid)})


async def h_mode_set(conn: Conn, rid: Any, params: dict) -> None:
    sid = str(params.get("session") or "").strip()
    mode = str(params.get("mode") or "").strip()
    if not sid or not mode:
        await conn.fail(rid, rpc_protocol.INVALID_PARAMS,
                        "params.session 与 params.mode 必须是非空字符串")
        return
    try:
        runtime.ensure_agent()
    except ConfigError as e:
        await conn.fail(rid, rpc_protocol.RUN_FAILED, str(e))
        return
    previous = runtime.get_mode(sid)
    if mode == previous:
        # 同值不重发通知（旧版 set_agent_mode(notify) 的语义）
        await conn.reply(rid, {"session": sid, "mode": mode, "previous": previous,
                               "changed": False, "notify": False})
        return
    try:
        runtime.set_mode(sid, mode)     # 非法值抛 ValueError → -32602
    except ValueError as exc:
        await conn.fail(rid, rpc_protocol.INVALID_PARAMS, f"非法 mode: {exc}")
        return
    log.info("会话 %s 模式切换 %s → %s（下一轮生效）", sid, previous, mode)
    await conn.reply(rid, {"session": sid, "mode": mode, "previous": previous,
                           "changed": True, "notify": True})
