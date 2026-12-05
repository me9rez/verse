"""Skill 注册表域 —— 每个技能一个文件夹 <HISTORY 同级>/skills/<id>/SKILL.md。

对齐 Claude Code 的习惯：SKILL.md = frontmatter（name/description）+ 正文
（= instructions，即给 Agent 的技能说明）。id 即文件夹名（slug 化）。
appdata 不再存 skills；这里是唯一持久层。frontmatter 用 TOML（与仓库 config 同款）。
"""
from __future__ import annotations

import json
import re
import shutil
import tomllib
from pathlib import Path

MAX_INSTRUCTIONS_BYTES = 256 * 1024   # 单个技能正文上限


def skills_dir(history_dir: Path) -> Path:
    return history_dir.parent / "skills"


def slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9_-]+", "-", name.lower()).strip("-")
    return s or "skill"


def _parse_skill(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    meta: dict = {}
    body = text
    if text.startswith("---"):
        head, _, body = text[3:].partition("---")
        try:
            meta = tomllib.loads(head)
        except tomllib.TOMLDecodeError:
            meta = {}
    fid = path.parent.name
    return {
        "id": fid,
        "name": str(meta.get("name") or fid),
        "description": str(meta.get("description") or ""),
        "instructions": body.strip(),
        "path": str(path),
    }


def load_all(history_dir: Path) -> list[dict[str, str]]:
    d = skills_dir(history_dir)
    out: list[dict[str, str]] = []
    if d.is_dir():
        for p in sorted(d.glob("*/SKILL.md")):
            try:
                out.append(_parse_skill(p))
            except (OSError, UnicodeDecodeError):
                continue   # 坏文件跳过，不拦整表
    return out


def save(history_dir: Path, sid: str, name: str, description: str, instructions: str) -> str:
    if not name.strip():
        raise ValueError("技能 name 必填")
    if len(instructions.encode("utf-8")) > MAX_INSTRUCTIONS_BYTES:
        raise ValueError("技能正文超过 256KB 上限")
    fid = slugify(sid.strip() or name.strip())
    d = skills_dir(history_dir) / fid
    d.mkdir(parents=True, exist_ok=True)
    fm = (f"---\nname = {json.dumps(name.strip(), ensure_ascii=False)}\n"
          f"description = {json.dumps(description.strip(), ensure_ascii=False)}\n---\n\n")
    path = d / "SKILL.md"
    path.write_text(fm + instructions.strip() + "\n", encoding="utf-8")
    return str(path)


def delete(history_dir: Path, sid: str) -> bool:
    d = skills_dir(history_dir) / slugify(sid)
    if not d.is_dir():
        return False
    shutil.rmtree(d)
    return True
