"""Skill 域的方法实现 —— skill/list · skill/save · skill/delete。

Skills 持久化在 <history 同级>/skills/<id>/SKILL.md（Claude Code 风格），
appdata 不再存 skills。前端 BotDialog 的勾选列表从 skill/list 拉取。
"""
from __future__ import annotations

from typing import Any

import bootstrap
import rpc_protocol
import skills as skills_domain
from rpc_protocol import Conn


async def h_skill_list(conn: Conn, rid: Any, params: dict) -> None:
    await conn.reply(rid, {"ok": True, "skills": skills_domain.load_all(bootstrap.HISTORY_DIR)})


async def h_skill_save(conn: Conn, rid: Any, params: dict) -> None:
    name = str(params.get("name") or "").strip()
    if not name:
        await conn.fail(rid, rpc_protocol.INVALID_PARAMS, "params.name 必填")
        return
    try:
        path = skills_domain.save(
            bootstrap.HISTORY_DIR,
            str(params.get("id") or ""),
            name,
            str(params.get("description") or ""),
            str(params.get("instructions") or params.get("content") or ""),
        )
    except ValueError as e:
        await conn.fail(rid, rpc_protocol.INVALID_PARAMS, str(e))
        return
    except OSError as e:
        await conn.fail(rid, rpc_protocol.RUN_FAILED, f"技能写入失败：{e}")
        return
    fid = skills_domain.slugify(str(params.get("id") or "") or name)
    await conn.reply(rid, {"ok": True, "id": fid, "path": path,
                           "skills": skills_domain.load_all(bootstrap.HISTORY_DIR)})


async def h_skill_delete(conn: Conn, rid: Any, params: dict) -> None:
    sid = str(params.get("id") or "").strip()
    if not sid:
        await conn.fail(rid, rpc_protocol.INVALID_PARAMS, "params.id 必填")
        return
    try:
        deleted = skills_domain.delete(bootstrap.HISTORY_DIR, sid)
    except OSError as e:
        await conn.fail(rid, rpc_protocol.RUN_FAILED, f"技能删除失败：{e}")
        return
    await conn.reply(rid, {"ok": True, "deleted": deleted,
                           "skills": skills_domain.load_all(bootstrap.HISTORY_DIR)})
