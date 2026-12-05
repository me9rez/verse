"""应用数据域的方法实现 —— data/get · data/set。

桌面前端的全部持久化数据（会话/Bot 档案/Skills/MCP 注册表/上次模型与主题）
由后端 appdata.json 承载，localStorage 不再存任何业务数据。
"""
from __future__ import annotations

from typing import Any

import appdata
import bootstrap
import rpc_protocol
from rpc_protocol import Conn


async def h_data_get(conn: Conn, rid: Any, params: dict) -> None:
    await conn.reply(rid, {"data": appdata.load(bootstrap.HISTORY_DIR), "path": appdata.appdata_path(bootstrap.HISTORY_DIR)})


async def h_data_set(conn: Conn, rid: Any, params: dict) -> None:
    data = params.get("data")
    if not isinstance(data, dict):
        await conn.fail(rid, rpc_protocol.INVALID_PARAMS, "params.data 必须是对象")
        return
    try:
        path = appdata.save(bootstrap.HISTORY_DIR, data)
    except ValueError as e:
        await conn.fail(rid, rpc_protocol.INVALID_PARAMS, str(e))
        return
    except OSError as e:
        await conn.fail(rid, rpc_protocol.RUN_FAILED, f"应用数据写入失败：{e}")
        return
    await conn.reply(rid, {"ok": True, "path": path})
