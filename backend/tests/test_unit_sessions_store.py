"""sessions_store 离线单测：SQLite 会话元数据的 upsert/list/delete。"""
from __future__ import annotations

import sessions_store


def test_upsert_list_delete(tmp_path):
    s1 = {"id": "s1", "serverSid": "vt-1", "botId": "b1", "title": "第一", "createdAt": 100, "updatedAt": 200}
    s2 = {"id": "s2", "serverSid": "vt-2", "botId": "b2", "title": "第二", "createdAt": 300, "updatedAt": 400}
    sessions_store.upsert(tmp_path, s1)
    sessions_store.upsert(tmp_path, s2)
    rows = sessions_store.list_sessions(tmp_path)
    assert [r["id"] for r in rows] == ["s2", "s1"], rows   # 按 updated_at 倒序
    assert rows[0]["title"] == "第二"
    # upsert 覆盖
    sessions_store.upsert(tmp_path, {"id": "s1", "serverSid": "vt-1x", "botId": "b1",
                                     "title": "改名", "createdAt": 100, "updatedAt": 500})
    rows = sessions_store.list_sessions(tmp_path)
    assert [r["id"] for r in rows] == ["s1", "s2"], rows   # 500 > 400 → s1 排前
    assert rows[0]["title"] == "改名" and rows[0]["serverSid"] == "vt-1x"
    assert sessions_store.delete(tmp_path, "s1") is True
    assert sessions_store.delete(tmp_path, "s1") is False
    assert [r["id"] for r in sessions_store.list_sessions(tmp_path)] == ["s2"]
