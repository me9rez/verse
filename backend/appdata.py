"""应用数据（appdata）薄存储：TOML 读写 + 原子覆盖 + null 剥离。

和历史快照分开放：`history/` 是 Agent 的会话事实源，`history/../appdata.toml`
才是桌面端的 UI 元数据（会话索引 / Bot 档案 / 主题等）。这里不做业务校验，
由调用方保证结构；只负责“整包、可回退、不写半截”。
"""
from __future__ import annotations

import os
import tempfile
import tomllib
from pathlib import Path
from typing import Any

import tomli_w

MAX_BYTES = 8_000_000


def appdata_path(history_dir: Path | str) -> Path:
    return Path(history_dir).resolve().parent / "appdata.toml"


def _strip_none(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _strip_none(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_strip_none(v) for v in value if v is not None]
    return value


def load(history_dir: Path | str) -> dict[str, Any]:
    path = appdata_path(history_dir)
    if not path.is_file():
        return {}
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def save(history_dir: Path | str, data: dict[str, Any]) -> str:
    if not isinstance(data, dict):
        raise TypeError("appdata 必须是对象")
    clean = _strip_none(data)
    text = tomli_w.dumps(clean)
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise ValueError(f"appdata 过大（上限 {MAX_BYTES} 字节）")
    path = appdata_path(history_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".appdata-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp_name, path)
    finally:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass
    return str(path)
