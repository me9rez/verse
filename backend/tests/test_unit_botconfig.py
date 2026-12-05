"""Bot 配置纯域单测：Skills / MCP 的边界与归一化。"""
from __future__ import annotations

import pytest

import botconfig


def test_skills_归一化与去重() -> None:
    skills = botconfig.normalize_skills([
        {"name": "code-review", "description": "审代码", "instructions": "先看测试。"},
    ])
    assert skills[0].name == "code-review"
    assert skills[0].description == "审代码"

    with pytest.raises(ValueError, match="重复"):
        botconfig.normalize_skills([
            {"name": "code-review", "description": "", "instructions": "x"},
            {"name": "code-review", "description": "", "instructions": "y"},
        ])


def test_skills_名字必须kebab且instructions不能空() -> None:
    with pytest.raises(ValueError, match="小写"):
        botconfig.normalize_skills([{"name": "Code Review", "description": "", "instructions": "x"}])
    with pytest.raises(ValueError, match="不能为空"):
        botconfig.normalize_skills([{"name": "ok", "description": "", "instructions": "  "}])


def test_mcp_stdio与http归一化() -> None:
    servers = botconfig.normalize_mcp_servers({
        "fs": {"command": "npx", "args": ["-y", "server"], "env": {"A": "1"},
               "continue_on_error": True, "startup_timeout": 20},
        "remote": {"url": "https://example.com/mcp", "transport": "http",
                   "headers": {"Authorization": "Bearer x"}},
    })
    assert servers["fs"]["command"] == "npx"
    assert servers["fs"]["env"] == {"A": "1"}
    assert servers["remote"]["transport"] == "streamable-http"
    assert servers["remote"]["headers"]["Authorization"] == "Bearer x"


def test_mcp_非法字段与超时() -> None:
    with pytest.raises(ValueError, match="二选一"):
        botconfig.normalize_mcp_servers({"x": {"command": "a", "url": "http://b"}})
    with pytest.raises(ValueError, match="未知字段"):
        botconfig.normalize_mcp_servers({"x": {"command": "a", "evil": 1}})
    with pytest.raises(ValueError, match="startup_timeout"):
        botconfig.normalize_mcp_servers({"x": {"command": "a", "startup_timeout": 0}})
    with pytest.raises(ValueError, match="名字"):
        botconfig.normalize_mcp_servers({"bad name": {"command": "a"}})


def test_normalize_config_空配置() -> None:
    cfg = botconfig.normalize_config("", None, None)
    assert cfg.configured is False
    assert cfg.skills == () and cfg.mcp_servers == {}
