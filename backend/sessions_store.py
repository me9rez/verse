"""会话元数据域 —— SQLite 存储（<history 同级>/sessions.db）。

会话元数据（id/server_sid/bot_id/title/created_at/updated_at）进 SQLite，
消息内容的事实源仍是 strands 快照 jsonl（session/messages 读取）。
appdata.toml 已取消：会话元数据归这里，应用配置归 config.toml。
sqlite3 是同步驱动；操作都很轻（毫秒级），调用方按需 to_thread 即可。
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id         TEXT PRIMARY KEY,
    server_sid TEXT NOT NULL DEFAULT '',
    bot_id     TEXT NOT NULL DEFAULT '',
    title      TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL DEFAULT 0,
    updated_at INTEGER NOT NULL DEFAULT 0
)
"""


def db_path(history_dir: Path) -> Path:
    return history_dir.parent / "sessions.db"


def _connect(history_dir: Path) -> sqlite3.Connection:
    path = db_path(history_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5)
    conn.execute(_SCHEMA)
    return conn


def list_sessions(history_dir: Path) -> list[dict[str, Any]]:
    with _connect(history_dir) as conn:
        rows = conn.execute(
            "SELECT id, server_sid, bot_id, title, created_at, updated_at "
            "FROM sessions ORDER BY updated_at DESC"
        ).fetchall()
    return [
        {"id": r[0], "serverSid": r[1], "botId": r[2], "title": r[3],
         "createdAt": r[4], "updatedAt": r[5]}
        for r in rows
    ]


def upsert(history_dir: Path, s: dict[str, Any]) -> None:
    with _connect(history_dir) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO sessions "
            "(id, server_sid, bot_id, title, created_at, updated_at) VALUES (?,?,?,?,?,?)",
            (str(s.get("id") or ""), str(s.get("serverSid") or ""), str(s.get("botId") or ""),
             str(s.get("title") or ""), int(s.get("createdAt") or 0), int(s.get("updatedAt") or 0)),
        )


def delete(history_dir: Path, sid: str) -> bool:
    with _connect(history_dir) as conn:
        cur = conn.execute("DELETE FROM sessions WHERE id = ?", (sid,))
        return cur.rowcount > 0
