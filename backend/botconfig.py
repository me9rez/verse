"""Bot 级配置的纯域校验：角色指令 / Skills / MCP servers。

桌面端每个 Bot 可以把这三样东西带到自己的线程里；协议只传结构化数据，
这里负责把不可信输入收敛成 harness 能直接吃的形状（不碰网络、不建进程）。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

MAX_INSTRUCTIONS = 4000
MAX_SKILLS = 20
MAX_SKILL_NAME = 64
MAX_SKILL_DESCRIPTION = 800
MAX_SKILL_INSTRUCTIONS = 20_000
MAX_MCP_SERVERS = 20
MAX_BOTS = 20

SKILL_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
MCP_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")

MCP_KEYS = {
    "command", "args", "env", "cwd", "url", "headers", "transport",
    "disabled", "continue_on_error", "auto_reconnect", "prefix", "startup_timeout",
}
MCP_TRANSPORTS = {"stdio", "sse", "streamable-http", "streamable_http", "http"}


@dataclass(frozen=True)
class SkillSpec:
    """一个内联 Agent Skill（SKILL.md 的 name/description/instructions 三件套）。"""

    name: str
    description: str
    instructions: str


@dataclass(frozen=True)
class BotProfile:
    """主 Bot 可调度的队友档案（名字 + 角色 + 模型 + Skills + MCP + 工作区）。"""

    name: str
    instructions: str
    skills: tuple[SkillSpec, ...] = ()
    mcp_servers: dict[str, dict[str, Any]] = field(default_factory=dict)
    model: str = ""
    effort: str = ""
    workspace: str = ""   # 空 = 服务端全局工作区


@dataclass(frozen=True)
class BotConfig:
    """一个 Bot 线程的服务端配置。空配置 = 使用默认 harness 指令。"""

    instructions: str = ""
    skills: tuple[SkillSpec, ...] = ()
    mcp_servers: dict[str, dict[str, Any]] = field(default_factory=dict)
    is_main: bool = False
    roster: tuple[BotProfile, ...] = ()
    model: str = ""
    effort: str = ""
    workspace: str = ""   # 本 Bot 的默认工作目录；空 = 全局 gateway.workspace

    @property
    def configured(self) -> bool:
        return bool(self.instructions or self.skills or self.mcp_servers
                    or self.is_main or self.roster or self.model or self.effort
                    or self.workspace)


def _text(raw: Any, field_name: str, *, max_len: int, allow_empty: bool = True) -> str:
    if raw is None:
        raw = ""
    if not isinstance(raw, str):
        raise TypeError(f"{field_name} 必须是字符串")
    value = raw.strip()
    if not allow_empty and not value:
        raise ValueError(f"{field_name} 不能为空")
    if len(value) > max_len:
        raise ValueError(f"{field_name} 过长（上限 {max_len} 字符）")
    return value


def normalize_instructions(raw: Any) -> str:
    return _text(raw, "instructions", max_len=MAX_INSTRUCTIONS)


def normalize_skills(raw: Any) -> tuple[SkillSpec, ...]:
    """校验 skills 数组 → 不可变 SkillSpec；名字必须是 kebab-case。

    只接受内联内容（name/description/instructions），不允许客户端指定路径：
    skill 文件读取要经过 sandbox，内联内容没有这个歧义。
    """
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise TypeError("skills 必须是数组")
    if len(raw) > MAX_SKILLS:
        raise ValueError(f"skills 最多 {MAX_SKILLS} 个（收到 {len(raw)}）")
    out: list[SkillSpec] = []
    seen: set[str] = set()
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise TypeError(f"skills[{i}] 必须是对象")
        name = _text(item.get("name"), f"skills[{i}].name", max_len=MAX_SKILL_NAME, allow_empty=False)
        if not SKILL_NAME_RE.fullmatch(name):
            raise ValueError(f"skills[{i}].name 只能用小写字母/数字/连字符（收到 {name!r}）")
        if name in seen:
            raise ValueError(f"skills 名字重复：{name}")
        seen.add(name)
        description = _text(item.get("description"), f"skills[{i}].description",
                            max_len=MAX_SKILL_DESCRIPTION)
        instructions = _text(item.get("instructions"), f"skills[{i}].instructions",
                             max_len=MAX_SKILL_INSTRUCTIONS, allow_empty=False)
        out.append(SkillSpec(name=name, description=description, instructions=instructions))
    return tuple(out)


def _string_map(raw: Any, field_name: str) -> dict[str, str]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise TypeError(f"{field_name} 必须是对象")
    if len(raw) > 40:
        raise ValueError(f"{field_name} 最多 40 项")
    out: dict[str, str] = {}
    for key, value in raw.items():
        if not isinstance(key, str) or not key.strip():
            raise ValueError(f"{field_name} 的 key 必须是非空字符串")
        if not isinstance(value, str):
            raise TypeError(f"{field_name}.{key} 必须是字符串")
        if len(key) > 128 or len(value) > 4000:
            raise ValueError(f"{field_name}.{key} 过长")
        out[key] = value
    return out


def _server_config(raw: Any, name: str) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise TypeError(f"mcp_servers.{name} 必须是对象")
    unknown = set(raw) - MCP_KEYS
    if unknown:
        raise ValueError(f"mcp_servers.{name} 含未知字段：{', '.join(sorted(unknown))}")

    cfg: dict[str, Any] = {}
    command = _text(raw.get("command"), f"mcp_servers.{name}.command", max_len=1000)
    url = _text(raw.get("url"), f"mcp_servers.{name}.url", max_len=2000)
    if command and url:
        raise ValueError(f"mcp_servers.{name} 的 command 与 url 只能二选一")
    if not command and not url:
        raise ValueError(f"mcp_servers.{name} 需要 command（stdio）或 url（HTTP）")
    if command:
        cfg["command"] = command
    if url:
        cfg["url"] = url

    args = raw.get("args")
    if args is not None:
        if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
            raise ValueError(f"mcp_servers.{name}.args 必须是字符串数组")
        if len(args) > 50 or any(len(a) > 1000 for a in args):
            raise ValueError(f"mcp_servers.{name}.args 过长（最多 50 项 / 单项 1000 字）")
        cfg["args"] = list(args)

    for key in ("env", "headers"):
        value = _string_map(raw.get(key), f"mcp_servers.{name}.{key}")
        if value:
            cfg[key] = value

    cwd = _text(raw.get("cwd"), f"mcp_servers.{name}.cwd", max_len=1000)
    if cwd:
        cfg["cwd"] = cwd

    transport = _text(raw.get("transport"), f"mcp_servers.{name}.transport", max_len=32)
    if transport:
        if transport.lower() not in MCP_TRANSPORTS:
            raise ValueError(f"mcp_servers.{name}.transport 不支持：{transport!r}")
        # 桌面端的 "http" 统一成 MCP 标准的 streamable-http
        cfg["transport"] = "streamable-http" if transport.lower() == "http" else transport.lower()

    prefix = _text(raw.get("prefix"), f"mcp_servers.{name}.prefix", max_len=64)
    if prefix:
        cfg["prefix"] = prefix

    for key in ("disabled", "continue_on_error", "auto_reconnect"):
        if key in raw:
            if not isinstance(raw[key], bool):
                raise ValueError(f"mcp_servers.{name}.{key} 必须是布尔值")
            cfg[key] = raw[key]

    if "startup_timeout" in raw:
        timeout = raw["startup_timeout"]
        if not isinstance(timeout, int) or isinstance(timeout, bool) or not (1 <= timeout <= 600):
            raise ValueError(f"mcp_servers.{name}.startup_timeout 必须是 1..600 的整数")
        cfg["startup_timeout"] = timeout

    return cfg


def normalize_mcp_servers(raw: Any) -> dict[str, dict[str, Any]]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise TypeError("mcp_servers 必须是对象（name → config）")
    if len(raw) > MAX_MCP_SERVERS:
        raise ValueError(f"mcp_servers 最多 {MAX_MCP_SERVERS} 个（收到 {len(raw)}）")
    out: dict[str, dict[str, Any]] = {}
    for name, cfg in raw.items():
        key = str(name).strip()
        if not MCP_NAME_RE.fullmatch(key):
            raise ValueError(f"mcp_servers 名字只能是字母/数字/下划线/连字符（收到 {name!r}）")
        out[key] = _server_config(cfg, key)
    return out


def normalize_bot_profiles(raw: Any) -> tuple[BotProfile, ...]:
    """主 Bot 的队友名单（只读调度，不落任何执行状态）。"""
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise TypeError("bots 必须是数组")
    if len(raw) > MAX_BOTS:
        raise ValueError(f"bots 最多 {MAX_BOTS} 个（收到 {len(raw)}）")
    out: list[BotProfile] = []
    seen: set[str] = set()
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise TypeError(f"bots[{i}] 必须是对象")
        name = _text(item.get("name"), f"bots[{i}].name", max_len=64, allow_empty=False)
        if name in seen:
            raise ValueError(f"bots 名字重复：{name}")
        seen.add(name)
        out.append(BotProfile(
            name=name,
            instructions=normalize_instructions(item.get("instructions", "")),
            skills=normalize_skills(item.get("skills")),
            mcp_servers=normalize_mcp_servers(item.get("mcp_servers")),
            model=normalize_model(item.get("model")),
            effort=normalize_effort(item.get("effort")),
            workspace=normalize_workspace(item.get("workspace")),
        ))
    return tuple(out)


def normalize_model(raw: Any) -> str:
    return _text(raw, "model", max_len=200)


def normalize_effort(raw: Any) -> str:
    value = _text(raw, "effort", max_len=32).lower()
    if value and value not in {"low", "medium", "high", "xhigh", "max", "off"}:
        raise ValueError(f"effort 不支持：{value!r}")
    return value


def normalize_workspace(raw: Any) -> str:
    """Bot 的默认工作目录（绝对路径；空 = 全局）。存在性在 build_agent 里兜底建目录。"""
    return _text(raw, "workspace", max_len=500)


def normalize_config(raw_instructions: Any, raw_skills: Any, raw_mcp: Any,
                     is_main: Any = False, raw_bots: Any = None,
                     raw_model: Any = "", raw_effort: Any = "",
                     raw_workspace: Any = "") -> BotConfig:
    if not isinstance(is_main, bool):
        raise TypeError("is_main 必须是布尔值")
    return BotConfig(
        instructions=normalize_instructions(raw_instructions),
        skills=normalize_skills(raw_skills),
        mcp_servers=normalize_mcp_servers(raw_mcp),
        is_main=is_main,
        roster=normalize_bot_profiles(raw_bots) if is_main else (),
        model=normalize_model(raw_model),
        effort=normalize_effort(raw_effort),
        workspace=normalize_workspace(raw_workspace),
    )
