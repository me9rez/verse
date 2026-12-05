"""会话元数据域的方法实现 —— session/list · session/save · session/delete。

元数据存 SQLite（sessions_store），appdata.toml 已取消。
"""
from __future__ import annotations

import asyncio
from typing import Any

import bootstrap
import rpc_protocol
import sessions_store
from rpc_protocol import Conn


async def h_session_list(conn: Conn, rid: Any, params: dict) -> None:
    sessions = await asyncio.to_thread(sessions_store.list_sessions, bootstrap.HISTORY_DIR)
    await conn.reply(rid, {"ok": True, "sessions": sessions})


async def h_session_save(conn: Conn, rid: Any, params: dict) -> None:
    sid = str(params.get("id") or "").strip()
    if not sid:
        await conn.fail(rid, rpc_protocol.INVALID_PARAMS, "params.id 必填")
        return
    record = {
        "id": sid,
        "serverSid": params.get("serverSid") or "",
        "botId": params.get("botId") or "",
        "title": params.get("title") or "",
        "createdAt": params.get("createdAt") or 0,
        "updatedAt": params.get("updatedAt") or 0,
    }
    await asyncio.to_thread(sessions_store.upsert, bootstrap.HISTORY_DIR, record)
    await conn.reply(rid, {"ok": True})


async def h_session_delete(conn: Conn, rid: Any, params: dict) -> None:
    sid = str(params.get("id") or "").strip()
    if not sid:
        await conn.fail(rid, rpc_protocol.INVALID_PARAMS, "params.id 必填")
        return
    deleted = await asyncio.to_thread(sessions_store.delete, bootstrap.HISTORY_DIR, sid)
    await conn.reply(rid, {"ok": True, "deleted": deleted})
