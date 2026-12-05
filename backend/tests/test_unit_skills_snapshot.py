"""skills/snapshot 域离线单测：SKILL.md 读写删、frontmatter 解析、快照→UI 轮次。"""
from __future__ import annotations

import base64
import json

import pytest

import skills as skills_domain
import snapshot

# ── skills ────────────────────────────────────────────────────

def test_skill_save_load_delete(tmp_path):
    hist = tmp_path / "history"
    p = skills_domain.save(hist, "", "My Cool Skill", "干什么的", "第一步…\n第二步…")
    assert "skills" in p and p.endswith("SKILL.md")
    all_skills = skills_domain.load_all(hist)
    assert len(all_skills) == 1
    s = all_skills[0]
    assert s["id"] == "my-cool-skill"
    assert s["name"] == "My Cool Skill"
    assert s["description"] == "干什么的"
    assert s["instructions"] == "第一步…\n第二步…"
    # 覆盖写 + 显式 id
    skills_domain.save(hist, "my-cool-skill", "改名", "新描述", "新正文")
    s2 = skills_domain.load_all(hist)[0]
    assert (s2["name"], s2["description"], s2["instructions"]) == ("改名", "新描述", "新正文")
    assert skills_domain.delete(hist, "my-cool-skill") is True
    assert skills_domain.load_all(hist) == []
    assert skills_domain.delete(hist, "my-cool-skill") is False


def test_skill_name必填与坏frontmatter兜底(tmp_path):
    with pytest.raises(ValueError):
        skills_domain.save(tmp_path, "", "  ", "", "")
    d = skills_domain.skills_dir(tmp_path)
    (d / "bad").mkdir(parents=True)
    (d / "bad" / "SKILL.md").write_text("---\n[ broken\n---\nbody", encoding="utf-8")
    (d / "ug").mkdir(parents=True)   # 没有 SKILL.md 的文件夹
    # 坏 frontmatter 不拦整表：兜底用文件夹名当 name，正文照收
    assert [(s["id"], s["name"], s["instructions"]) for s in skills_domain.load_all(tmp_path)] == [("bad", "bad", "body")]


# ── snapshot ──────────────────────────────────────────────────

PNG_B64 = base64.b64encode(b"\x89PNG").decode()


def _msg(role, contents, mid):
    return json.dumps({"type": "message", "role": role, "contents": contents, "message_id": mid})


def test_snapshot解析_text_image_tool(tmp_path):
    hist = tmp_path / "history"
    hist.mkdir(parents=True)
    lines = [
        _msg("user", [{"type": "text", "text": "看图"},
                      {"type": "data", "uri": f"data:image/png;base64,{PNG_B64}"}], "u1"),
        _msg("assistant", [
            {"type": "text", "text": "收到"},
            {"type": "function_call", "call_id": "c1", "name": "todos_add",
             "arguments": json.dumps({"todos": "abc"}, ensure_ascii=False)},
        ], "a1"),
        _msg("assistant", [
            {"type": "function_result", "call_id": "c1", "result": "done"},
            {"type": "text", "text": "完成"},
        ], "a2"),
        json.dumps({"type": "summary", "text": "非消息行"}),   # 应被忽略
    ]
    (hist / "s1.jsonl").write_text("\n".join(lines), encoding="utf-8")
    turns = snapshot.load_turns(hist, "s1")
    assert turns is not None and len(turns) == 3
    u, a1, a2 = turns
    assert (u["role"], u["text"]) == ("user", "看图")
    assert u["images"][0]["media_type"] == "image/png" and u["images"][0]["data"] == PNG_B64
    assert a1["tools"][0]["name"] == "todos_add" and a1["tools"][0]["arg"] == "abc"
    # 跨行配对：result 在下一条消息 → 输出回填到含 call 的那条 turn（a1）
    assert a1["tools"][0]["output"] == "done" and a1["tools"][0]["status"] == "ok"
    assert a2["text"] == "完成" and a2["tools"] == []
    assert snapshot.load_turns(hist, "不存在") is None


def test_snapshot恢复todo清单(tmp_path):
    hist = tmp_path / "history"
    hist.mkdir(parents=True)
    todos = [
        {"content": "读代码", "activeForm": "读代码中", "status": "completed"},
        {"content": "改实现", "activeForm": "改实现中", "status": "in_progress"},
        {"content": "跑测试", "activeForm": "跑测试中", "status": "pending"},
        {"content": "坏状态", "activeForm": "", "status": "weird"},
    ]
    lines = [
        _msg("assistant", [
            {"type": "function_call", "call_id": "c1", "name": "todo_write",
             "arguments": json.dumps({"todos": todos}, ensure_ascii=False)},
        ], "a1"),
        _msg("assistant", [
            {"type": "function_result", "call_id": "c1", "result": "1 todo remaining"},
        ], "a2"),
    ]
    (hist / "s2.jsonl").write_text("\n".join(lines), encoding="utf-8")
    turns = snapshot.load_turns(hist, "s2")
    assert turns is not None
    turn = turns[0]
    assert turn["todos"][1] == {"content": "改实现", "activeForm": "改实现中", "status": "in_progress"}
    assert turn["todos"][3]["status"] == "pending"          # 未知状态兜底
    assert "todos" not in turn["tools"][0]                  # 不混进工具卡
