"""Verse 配置 —— 全仓库唯一读 TOML 配置的地方（Kimi Code 同款格式，snake_case）。

文件与优先级（后者覆盖前者；标量替换、表递归深合并）：
  1. 内置默认值（DEFAULTS）
  2. $VERSE_HOME/config.toml   （默认 ~/.verse/config.toml，用户级）
  3. <repo>/.verse/local.toml  （项目级，同 schema）
唯一环境变量 VERSE_HOME = 换目录（测试隔离也靠它），不参与业务配置。
坏文件：stderr 警告 + 跳过该文件回退默认值，绝不中断启动。
密钥：providers.<name>.api_key 明文存文件；sanitize() 之后才允许下发前端。
"""
from __future__ import annotations

import copy
import os
import re
import sys
import tomllib
from pathlib import Path
from typing import Any

import tomli_w


class ConfigError(Exception):
    """配置缺失/非法，携带给人看的中文消息（会变成 -32000 的 error.message）。"""


# Kimi Code 同款 [models.*] 字段白名单（config-files.html#models）。
# overrides 子表禁止覆盖身份与端点三键——Kimi 语义：provider/model/base_url 不接受。
MODEL_FIELDS: set[str] = {
    "provider", "model", "max_context_size", "max_input_size", "max_output_size",
    "capabilities", "support_efforts", "default_effort", "off_effort",
    "base_url", "display_name", "reasoning_key", "adaptive_thinking",
}
OVERRIDE_FORBIDDEN: set[str] = {"provider", "model", "base_url"}

# provider/model 配置写入（provider/set 等 RPC）：名字、type 白名单
MASK = "***set***"   # sanitize 的脱敏标记；客户端回传它 = 保持现有密钥不变
PROVIDER_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
PROVIDER_TYPES = {"openai", "openai_responses"}
# 别名沿用 Kimi 形态：允许 provider/name、name:tag 这类（如默认的 wb2api/cn:hy3）
MODEL_ALIAS_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9/_:.-]{0,63}$")
MODEL_ID_MAX = 200
# capabilities 是显式追加式标签（images.py 按 image_in 门控，宁缺毋滥，写错名不如直接拒）
KNOWN_CAPABILITIES = {"image_in"}
# 思考档位：off 是用户-facing、经 off_effort 映射，不进 support_efforts；max 只能显式配
KNOWN_EFFORTS = ("low", "medium", "high", "xhigh", "max")


DEFAULTS: dict[str, Any] = {
    "default_model": "wb2api/cn:hy3",
    "gateway": {"host": "127.0.0.1", "port": 8765, "workspace": "", "history": "", "log_level": "INFO"},
    "providers": {},
    "models": {},
}

def verse_home() -> Path:
    return Path(os.environ.get("VERSE_HOME") or Path.home() / ".verse")


def _read_toml(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        with path.open("rb") as f:
            return tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        print(f"[config] {path} 解析失败，已忽略（回退默认值）：{e}", file=sys.stderr)
        return None


def _merge(base: dict[str, Any], over: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def effective_model(mdef: dict[str, Any]) -> dict[str, Any]:
    """[models."<alias>"] 应用 overrides 覆盖后的 effective 视图（Kimi 同款语义）。

    有 override 的键用 override，否则用顶层字段；overrides 里的 provider/model/base_url
    被剔除（身份与端点不可覆盖），白名单外的键原样透传（向前兼容新字段）。
    """
    over = mdef.get("overrides")
    if not isinstance(over, dict):
        return copy.deepcopy(mdef)
    base = {k: v for k, v in mdef.items() if k != "overrides"}
    allowed = {k: v for k, v in over.items() if k not in OVERRIDE_FORBIDDEN}
    return _merge(base, allowed)


def load_config(project_root: Path) -> tuple[dict[str, Any], list[str]]:
    """返回 (effective_config, 实际读到的文件绝对路径)。"""
    files: list[str] = []
    cfg = copy.deepcopy(DEFAULTS)
    for p in (verse_home() / "config.toml", project_root / ".verse" / "local.toml"):
        data = _read_toml(p)
        if data is not None:
            cfg = _merge(cfg, data)
            files.append(str(p.resolve()))
    # 三文件合并完统一应用 overrides：rpc_server 等消费者拿到的直接是 effective 值
    for alias, m in list(cfg.get("models", {}).items()):
        if isinstance(m, dict):
            cfg["models"][alias] = effective_model(m)
    return cfg, files


def resolve_provider_key(p: dict[str, Any]) -> str:
    """api_key 直取；为空则查 Kimi 同款 [providers.X.env] 子表（只读配置文件，不读 shell）。"""
    key = p.get("api_key") or ""
    if key:
        return str(key)
    for v in (p.get("env") or {}).values():
        if isinstance(v, str) and v:
            return v
    return ""


def sanitize(cfg: dict[str, Any]) -> dict[str, Any]:
    """下发前端前的脱敏视图：api_key → '***set***'|''，明文永不出现。"""
    providers = [
        {"name": n, "type": str(p.get("type", "openai")), "base_url": str(p.get("base_url", "")),
         "api_key": MASK if resolve_provider_key(p) else ""}
        for n, p in sorted(cfg.get("providers", {}).items())
    ]
    models = [
        {"alias": a, "provider": str(m.get("provider", "")), "model": str(m.get("model", "")),
         "max_context_size": int(m.get("max_context_size", 0)),
         "max_input_size": int(m.get("max_input_size", 0)),
         "max_output_size": int(m.get("max_output_size", 0)),
         "capabilities": [str(c) for c in m.get("capabilities", [])],
         "support_efforts": [str(e) for e in m.get("support_efforts", [])],
         "default_effort": str(m.get("default_effort", "")),
         "off_effort": str(m.get("off_effort", "")),
         "base_url": str(m.get("base_url", "")),
         "display_name": str(m.get("display_name") or m.get("model", "")),
         "reasoning_key": str(m.get("reasoning_key", "")),
         "adaptive_thinking": m.get("adaptive_thinking")}
        for a, m in sorted(cfg.get("models", {}).items())
    ]
    return {
        "default_model": str(cfg.get("default_model", "")),
        "gateway": cfg.get("gateway", {}),
        "providers": providers,
        "models": models,
        # 应用配置（桌面端）：Bot 档案 / MCP 注册表 / UI 偏好，存用户级 config.toml
        # （appdata.toml 已取消）。bots/mcps 是前端自己维护的结构，这里原样透传。
        "bots": [b for b in cfg.get("bots", []) if isinstance(b, dict)],
        "mcps": [m for m in cfg.get("mcps", []) if isinstance(m, dict)],
        "ui": dict(cfg.get("ui", {}) or {}),
    }

# ── provider/model 配置写入（provider/set 等 RPC 的领域层）──────────────
# 约定：这些函数只操作「用户级文件内容」（read_user_config 的返回值），不碰
# effective 视图——local.toml 是项目级的，编辑不落盘到它；引用检查（模型指向
# 的 provider 是否存在、default_model 是否会被删）用调用方传入的 effective 数据。


def read_user_config() -> dict[str, Any]:
    """用户级 config.toml 的原始内容（不合并默认值/local.toml）；文件不存在 = {}。"""
    data = _read_toml(verse_home() / "config.toml")
    return copy.deepcopy(data) if data else {}


def write_user_config(data: dict[str, Any]) -> str:
    """整个用户级文件原子替换写回（其他顶层表原样保留）→ 文件绝对路径。"""
    home = verse_home()
    home.mkdir(parents=True, exist_ok=True)
    path = home / "config.toml"
    with path.open("wb") as f:
        tomli_w.dump(data, f)
    return str(path)


def _providers_table(user: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(user.get("providers"), dict):
        user["providers"] = {}
    return user["providers"]


def _models_table(user: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(user.get("models"), dict):
        user["models"] = {}
    return user["models"]


def upsert_provider(user: dict[str, Any], raw_name: Any, patch: dict[str, Any]) -> dict[str, Any]:
    """新增/更新一个 provider → 新的 user dict（不 mutate 入参）。

    api_key 语义：非空且不是脱敏标记 → 写入；空串/缺省/\"***set***\" → 保持现有密钥
    （防止前端把脱敏回显写回文件）；显式清空用 provider/delete 重建。
    base_url 语义：非空 → 设置；显式空串 → 清除；缺省 → 保持。
    """
    name = str(raw_name or "").strip()
    if not PROVIDER_NAME_RE.fullmatch(name):
        raise ConfigError(f"provider 名只能是字母/数字/下划线/连字符（收到 {raw_name!r}）")
    ptype = str(patch.get("type") or "openai").strip().lower()
    if ptype not in PROVIDER_TYPES:
        raise ConfigError(f"type 只支持 openai / openai_responses（收到 {ptype!r}）")
    base_url = str(patch.get("base_url") or "").strip()
    if base_url and not base_url.startswith(("http://", "https://")):
        raise ConfigError(f"base_url 必须是 http(s) URL（收到 {base_url!r}）")

    out = copy.deepcopy(user)
    table = _providers_table(out)
    raw_entry = table.get(name)
    entry: dict[str, Any] = copy.deepcopy(raw_entry) if isinstance(raw_entry, dict) else {}
    entry["type"] = ptype
    if base_url:
        entry["base_url"] = base_url
    elif "base_url" in patch and patch.get("base_url") is not None:
        entry.pop("base_url", None)          # 显式空串 = 清除
    key = str(patch.get("api_key") or "").strip()
    if key and key != MASK:
        entry["api_key"] = key
    table[name] = entry
    return out


def delete_provider(user: dict[str, Any], raw_name: Any, effective_models: dict[str, str]) -> dict[str, Any]:
    """删除 provider；effective_models（alias → provider 名，含 local.toml）有引用时拒绝。"""
    name = str(raw_name or "").strip()
    if not name:
        raise ConfigError("provider 名不能为空")
    used = sorted(a for a, p in effective_models.items() if p == name)
    if used:
        raise ConfigError(f"提供商 {name} 还被模型引用：{', '.join(used)}，先删除对应模型")
    out = copy.deepcopy(user)
    table = _providers_table(out)
    if name not in table:
        raise ConfigError(f"提供商 {name} 不在用户配置里（可能来自 local.toml，无法在此删除）")
    del table[name]
    return out


def upsert_model(user: dict[str, Any], raw_alias: Any, patch: dict[str, Any],
                 effective_providers: set[str]) -> dict[str, Any]:
    """新增/更新一个 [models.<alias>] 条目；provider 必须已存在（用户文件或 local.toml）。"""
    alias = str(raw_alias or "").strip()
    if not MODEL_ALIAS_RE.fullmatch(alias):
        raise ConfigError(f"模型别名只能是字母/数字/._:-（收到 {raw_alias!r}）")
    provider = str(patch.get("provider") or "").strip()
    if provider not in effective_providers:
        raise ConfigError(f"provider {provider!r} 不存在，先添加提供商")
    model_id = str(patch.get("model") or "").strip()
    if not model_id or len(model_id) > MODEL_ID_MAX:
        raise ConfigError("model id 必须是非空字符串（≤200 字符）")

    out = copy.deepcopy(user)
    table = _models_table(out)
    raw_entry = table.get(alias)
    entry: dict[str, Any] = copy.deepcopy(raw_entry) if isinstance(raw_entry, dict) else {}
    entry["provider"] = provider
    entry["model"] = model_id
    display = str(patch.get("display_name") or "").strip()
    if display:
        entry["display_name"] = display
    else:
        entry.pop("display_name", None)
    for field in ("max_context_size", "max_input_size", "max_output_size"):
        value = patch.get(field)
        if value in (None, ""):
            entry.pop(field, None)
            continue
        try:
            n = int(value)
        except (TypeError, ValueError) as e:
            raise ConfigError(f"{field} 必须是整数（收到 {value!r}）") from e
        if n < 0:
            raise ConfigError(f"{field} 不能为负数（收到 {n}）")
        entry[field] = n
    for field in ("capabilities", "support_efforts"):
        value = patch.get(field)
        if value is None:
            continue
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise ConfigError(f"{field} 必须是字符串数组")
        if not value:
            entry.pop(field, None)
            continue
        known = KNOWN_CAPABILITIES if field == "capabilities" else KNOWN_EFFORTS
        unknown = [v for v in value if v not in known]
        if unknown:
            hint = "、".join(sorted(known))
            raise ConfigError(f"{field} 含未知值：{', '.join(unknown)}（可选：{hint}）")
        # 去重保序
        entry[field] = list(dict.fromkeys(value))
    efforts = entry.get("support_efforts") or []
    default_effort = str(patch.get("default_effort") or "").strip()
    if not default_effort:
        entry.pop("default_effort", None)
    else:
        if not efforts:
            raise ConfigError("default_effort 需要先配置 support_efforts")
        if default_effort not in efforts:
            raise ConfigError(f"default_effort {default_effort!r} 不在 support_efforts 里")
        entry["default_effort"] = default_effort
    off_effort = str(patch.get("off_effort") or "").strip()
    if off_effort:
        if len(off_effort) > 40:
            raise ConfigError("off_effort 过长（≤40 字符）")
        entry["off_effort"] = off_effort
    else:
        entry.pop("off_effort", None)
    reasoning_key = str(patch.get("reasoning_key") or "").strip()
    if reasoning_key:
        if len(reasoning_key) > 60:
            raise ConfigError("reasoning_key 过长（≤60 字符）")
        entry["reasoning_key"] = reasoning_key
    else:
        entry.pop("reasoning_key", None)
    adaptive = patch.get("adaptive_thinking")
    if adaptive is None or adaptive == "":
        entry.pop("adaptive_thinking", None)
    elif isinstance(adaptive, bool):
        entry["adaptive_thinking"] = adaptive
    else:
        raise ConfigError(f"adaptive_thinking 必须是布尔值（收到 {adaptive!r}）")
    base_url = str(patch.get("base_url") or "").strip()
    if base_url:
        if not base_url.startswith(("http://", "https://")):
            raise ConfigError(f"base_url 必须是 http(s) URL（收到 {base_url!r}）")
        entry["base_url"] = base_url
    else:
        entry.pop("base_url", None)
    table[alias] = entry
    return out


def delete_model(user: dict[str, Any], raw_alias: Any, effective_default: str) -> dict[str, Any]:
    """删除模型条目；是当前 default_model 时拒绝（切走再删）。"""
    alias = str(raw_alias or "").strip()
    if not alias:
        raise ConfigError("模型别名不能为空")
    if alias == effective_default:
        raise ConfigError(f"{alias} 是当前 default_model，先切换到别的模型再删除")
    out = copy.deepcopy(user)
    table = _models_table(out)
    if alias not in table:
        raise ConfigError(f"模型 {alias} 不在用户配置里（可能来自 local.toml，无法在此删除）")
    del table[alias]
    return out


# ── 应用配置写入（bots / mcps / ui，存用户级 config.toml 的顶层表）────────
# appdata.toml 已取消：桌面端的 Bot 档案、MCP 注册表、UI 偏好归 config.toml。
# 结构由前端维护（与 session/configure 的 Bot 档案同形状），这里只做形状与
# 数量上限校验，不解释字段语义；密钥类内容不应进这些表（api_key 走 providers）。

MAX_APP_BOTS = 50
MAX_APP_MCPS = 50


def _check_app_entries(raw: Any, label: str, max_n: int) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        raise ConfigError(f"{label} 必须是数组")
    if len(raw) > max_n:
        raise ConfigError(f"{label} 最多 {max_n} 条")
    out: list[dict[str, Any]] = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ConfigError(f"{label}[{i}] 必须是对象")
        if not str(item.get("id") or "").strip():
            raise ConfigError(f"{label}[{i}].id 不能为空")
        out.append(copy.deepcopy(item))
    return out


def set_bots(user: dict[str, Any], raw: Any) -> dict[str, Any]:
    """整体替换 [bots] 表（Bot 档案数组，含启用的 skill/mcp id）。"""
    out = copy.deepcopy(user)
    out["bots"] = _check_app_entries(raw, "bots", MAX_APP_BOTS)
    return out


def set_mcps(user: dict[str, Any], raw: Any) -> dict[str, Any]:
    """整体替换 [mcps] 表（全局 MCP server 定义数组）。"""
    out = copy.deepcopy(user)
    out["mcps"] = _check_app_entries(raw, "mcps", MAX_APP_MCPS)
    return out


def set_ui(user: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """合并 [ui] 表（currentId / model / theme 等 UI 偏好）。"""
    if not isinstance(patch, dict):
        raise ConfigError("ui 必须是对象")
    out = copy.deepcopy(user)
    ui: dict[str, Any] = out["ui"] if isinstance(out.get("ui"), dict) else {}
    allowed = {"currentId", "model", "theme"}
    for k, v in patch.items():
        if k not in allowed:
            continue   # 未知字段忽略（协议只加不改，前端多余字段不报错）
        if v is None or isinstance(v, (str, int, float, bool)):
            ui[k] = v
    out["ui"] = ui
    return out
