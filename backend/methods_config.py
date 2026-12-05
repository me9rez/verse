"""配置与能力发现域的方法实现 —— config/get · initialize · ping · provider/model 配置写入。

config/get 是密钥唯一可能的出口，所以脱敏由 config.sanitize 独占负责（明文 key 永不下发）；
thinking.effort 是运行时状态（不进 toml），挂在这里是为了前端重连后恢复档位显示。
provider/model 写入只落用户级 config.toml（local.toml 是项目级，编辑界面不碰它）；
引用检查（provider 被哪些模型引用、default_model 是否被删）用 effective 视图，
写入成功后重读配置 + 丢弃所有会话 Agent（懒重建，磁盘历史不受影响）。
"""
from __future__ import annotations

import logging
from typing import Any

import httpx

import bootstrap
import config
import rpc_protocol
import runtime
from config import ConfigError, sanitize
from rpc_protocol import Conn

log = logging.getLogger("verse-agent-rpc")


async def h_config_get(conn: Conn, rid: Any, params: dict) -> None:
    """脱敏配置视图 + 实际读到的 toml 绝对路径。"""
    view = sanitize(bootstrap.CFG)
    view["thinking"] = {"effort": runtime.RT.effort}   # 前端重连后恢复档位显示（不进 toml，非配置）
    await conn.reply(rid, {"config": view, "sources": bootstrap.CFG_FILES})


def _write_and_refresh(user: dict) -> str:
    """写用户级 toml → 重读 → 丢所有 Agent（懒重建）→ 返回文件路径。"""
    path = config.write_user_config(user)
    runtime.refresh_after_config_write()
    log.info("provider/model 配置已写入 %s，Agent 全部重建待命", path)
    return path


def _effective_models() -> dict[str, str]:
    """effective 视图里 alias → provider 名（引用检查含 local.toml 定义）。"""
    return {a: str(m.get("provider", "")) for a, m in bootstrap.CFG.get("models", {}).items()
            if isinstance(m, dict)}


def _effective_providers() -> set[str]:
    return set(bootstrap.CFG.get("providers", {}).keys())


async def h_provider_set(conn: Conn, rid: Any, params: dict) -> None:
    """新增/更新提供商：落用户级 config.toml，api_key 缺省/回显 = 保持现有密钥。"""
    try:
        user = config.upsert_provider(config.read_user_config(), params.get("name"), params)
        path = _write_and_refresh(user)
    except ConfigError as e:
        await conn.fail(rid, rpc_protocol.INVALID_PARAMS, str(e))
        return
    except OSError as e:
        await conn.fail(rid, rpc_protocol.RUN_FAILED, f"配置文件写入失败：{e}")
        return
    await conn.reply(rid, {"ok": True, "name": str(params.get("name") or "").strip(),
                           "path": path, "providers": sanitize(bootstrap.CFG)["providers"]})


async def h_provider_delete(conn: Conn, rid: Any, params: dict) -> None:
    try:
        user = config.delete_provider(config.read_user_config(), params.get("name"), _effective_models())
        path = _write_and_refresh(user)
    except ConfigError as e:
        await conn.fail(rid, rpc_protocol.INVALID_PARAMS, str(e))
        return
    except OSError as e:
        await conn.fail(rid, rpc_protocol.RUN_FAILED, f"配置文件写入失败：{e}")
        return
    await conn.reply(rid, {"ok": True, "path": path, "providers": sanitize(bootstrap.CFG)["providers"]})


async def h_model_set_config(conn: Conn, rid: Any, params: dict) -> None:
    """新增/更新 [models.<alias>]：provider 必须已存在；写完重读配置。"""
    try:
        user = config.upsert_model(config.read_user_config(), params.get("alias"),
                                   params, _effective_providers())
        path = _write_and_refresh(user)
    except ConfigError as e:
        await conn.fail(rid, rpc_protocol.INVALID_PARAMS, str(e))
        return
    except OSError as e:
        await conn.fail(rid, rpc_protocol.RUN_FAILED, f"配置文件写入失败：{e}")
        return
    await conn.reply(rid, {"ok": True, "alias": str(params.get("alias") or "").strip(),
                           "path": path, "models": sanitize(bootstrap.CFG)["models"]})


async def h_model_config_delete(conn: Conn, rid: Any, params: dict) -> None:
    default = str(bootstrap.CFG.get("default_model", ""))
    try:
        user = config.delete_model(config.read_user_config(), params.get("alias"), default)
        path = _write_and_refresh(user)
    except ConfigError as e:
        await conn.fail(rid, rpc_protocol.INVALID_PARAMS, str(e))
        return
    except OSError as e:
        await conn.fail(rid, rpc_protocol.RUN_FAILED, f"配置文件写入失败：{e}")
        return
    await conn.reply(rid, {"ok": True, "path": path, "models": sanitize(bootstrap.CFG)["models"]})


async def h_initialize(conn: Conn, rid: Any, params: dict) -> None:
    """握手：服务端身份 + 当前 model/provider + 能力清单（客户端据此判断服务端版本）。"""
    await conn.reply(rid, {
        "server": rpc_protocol.SERVER_NAME, "version": rpc_protocol.SERVER_VERSION,
        "provider": runtime.RT.provider, "model": runtime.RT.model,
        "methods": list(rpc_protocol.METHODS)})


async def h_ping(conn: Conn, rid: Any, params: dict) -> None:
    await conn.reply(rid, {"pong": True})

MAX_FETCHED_MODELS = 200   # /models 列表截断上限，防异常端点回天量数据


async def h_provider_models(conn: Conn, rid: Any, params: dict) -> None:
    """请求 {base_url}/models 拉取提供商的模型 id 列表（OpenAI 兼容端点）。

    参数：name（已保存的提供商，提供 base_url/api_key 缺省）+ 可选 base_url/api_key
    覆盖（支持「保存前先试端点」）。密钥规则与 provider/set 相同：回显脱敏值不算明文。
    """
    name = str(params.get("name") or "").strip()
    pdef = bootstrap.CFG.get("providers", {}).get(name) or {}
    if name and not pdef:
        await conn.fail(rid, rpc_protocol.INVALID_PARAMS, f"提供商 {name!r} 不存在")
        return
    base_url = str(params.get("base_url") or "").strip() or str(pdef.get("base_url") or "")
    if not base_url.startswith(("http://", "https://")):
        await conn.fail(rid, rpc_protocol.INVALID_PARAMS, "base_url 缺失或非法（需要 http(s) URL）")
        return
    api_key = str(params.get("api_key") or "").strip()
    if not api_key or api_key == config.MASK:
        api_key = config.resolve_provider_key(pdef) if pdef else ""

    url = base_url.rstrip("/") + "/models"
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    try:
        async with httpx.AsyncClient(timeout=10.0) as http:
            resp = await http.get(url, headers=headers)
    except httpx.HTTPError as e:
        await conn.fail(rid, rpc_protocol.RUN_FAILED, f"请求 {url} 失败：{e}"[:600])
        return
    if resp.status_code != 200:
        await conn.fail(rid, rpc_protocol.RUN_FAILED,
                        f"端点返回 HTTP {resp.status_code}：{resp.text[:200]}")
        return
    try:
        payload = resp.json()
    except ValueError:
        await conn.fail(rid, rpc_protocol.RUN_FAILED, "端点响应不是合法 JSON")
        return
    items = payload.get("data") if isinstance(payload, dict) else payload
    ids: set[str] = set()
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"].strip():
                ids.add(item["id"].strip())
    if len(ids) > MAX_FETCHED_MODELS:
        ids = set(sorted(ids)[:MAX_FETCHED_MODELS])
    log.info("provider %s /models 拉取到 %d 个模型", name or "(inline)", len(ids))
    await conn.reply(rid, {"ok": True, "name": name, "models": sorted(ids)})


# ── 应用配置（bots / mcps / ui → 用户级 config.toml；appdata.toml 已取消）──


async def h_bots_set(conn: Conn, rid: Any, params: dict) -> None:
    try:
        user = config.set_bots(config.read_user_config(), params.get("bots"))
        path = config.write_user_config(user)
    except (config.ConfigError, TypeError, ValueError) as e:
        await conn.fail(rid, rpc_protocol.INVALID_PARAMS, str(e))
        return
    bootstrap.reload_config()
    await conn.reply(rid, {"ok": True, "path": path,
                           "bots": sanitize(bootstrap.CFG)["bots"]})


async def h_mcps_set(conn: Conn, rid: Any, params: dict) -> None:
    try:
        user = config.set_mcps(config.read_user_config(), params.get("mcps"))
        path = config.write_user_config(user)
    except (config.ConfigError, TypeError, ValueError) as e:
        await conn.fail(rid, rpc_protocol.INVALID_PARAMS, str(e))
        return
    bootstrap.reload_config()
    await conn.reply(rid, {"ok": True, "path": path,
                           "mcps": sanitize(bootstrap.CFG)["mcps"]})


async def h_ui_set(conn: Conn, rid: Any, params: dict) -> None:
    try:
        user = config.set_ui(config.read_user_config(), params)
        path = config.write_user_config(user)
    except (config.ConfigError, TypeError, ValueError) as e:
        await conn.fail(rid, rpc_protocol.INVALID_PARAMS, str(e))
        return
    await conn.reply(rid, {"ok": True, "path": path, "ui": sanitize(bootstrap.CFG)["ui"]})
