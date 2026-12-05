"""运行时状态域 —— 进程级可变状态的唯一归处 + 每会话 Agent 复用。

所有状态读写都走 `runtime.RT.<字段>`，切换模型的唯一写点是 set_model()。

会话模型（Strands）：一个 session 一个 `strands.Agent`，Agent 自带对话历史，
`SnapshotSessionManager` 负责按 session_id 落盘/恢复。所以这里缓存 sid → Agent：
  - 同一会话跨轮复用同一个 Agent（历史、状态都在它身上，并发由 dispatch 的忙门挡住）；
  - 跨连接/跨进程恢复由构造 Agent 时自动读快照完成（磁盘目录 = bootstrap.HISTORY_DIR）；
  - 切换模型清空缓存 = 下次访问时按新模型重建；磁盘历史不受影响。
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import bootstrap
import delegation
import harness
import thinking
from botconfig import BotConfig, BotProfile

log = logging.getLogger("verse-agent-rpc")


@dataclass
class Runtime:
    """当前模型/provider/思考档位 + 每会话 Agent。"""

    model: str                              # 当前 model 的权威回显（initialize.result.model）
    provider: str = ""                      # 当前 provider 表名
    effort: str = ""                        # 当前思考档位（空 = 不向端点发思考参数）
    agents: dict[str, Any] = field(default_factory=dict)    # sid → strands.Agent
    configs: dict[str, BotConfig] = field(default_factory=dict)  # sid → Bot 角色/Skills/MCP


RT = Runtime(model=bootstrap.DEFAULT_MODEL_ALIAS)


def ensure_agent() -> None:
    """惰性引导：只做 cwd/路径初始化；具体模型/密钥由 agent_for 按 Bot 的覆盖值校验。"""
    # cwd 必须是工作区：文件工具的相对路径都落在 WORKSPACE（init 幂等，重复调用无害）
    bootstrap.init()


def _apply_model_params(agent: Any, model_ref: str, effort: str) -> None:
    """把模型档位 / 输出预留写进任意 Agent 的请求参数（主 Bot 与子 Bot 共用）。"""
    provider = harness.resolve_model(bootstrap.CFG, model_ref)[0]
    effort = thinking.calibrate(bootstrap.CFG, model_ref, effort)
    params = dict(thinking.run_options(bootstrap.CFG, provider, model_ref, effort) or {})
    budget = harness.context_budget(bootstrap.CFG["models"].get(model_ref) or {})
    max_out = int(budget.get("max_output_tokens") or 0)
    if max_out > 0:
        pdef = bootstrap.CFG["providers"].get(provider) or {}
        key = "max_output_tokens" if str(pdef.get("type", "openai")).lower() == "openai_responses" else "max_tokens"
        params[key] = max_out
    if params:
        agent.model.update_config(params=params)


def apply_model_params(agent: Any, session: str) -> None:
    """按会话 Bot 的覆盖值（空 = 全局）应用模型参数。"""
    cfg = get_bot_config(session)
    _apply_model_params(agent, cfg.model or RT.model, cfg.effort or RT.effort)


async def _run_delegated(profile: BotProfile, task: str) -> str:
    """跑一次性的队友任务：独立 Agent、不落盘，结束后 shutdown（含 MCP 子进程）。"""
    sid = f"delegate-{uuid.uuid4().hex[:12]}"
    model_ref = profile.model or RT.model
    ws = Path(profile.workspace) if profile.workspace else bootstrap.WORKSPACE
    _, agent, _, _ = harness.build_agent(
        bootstrap.CFG, model_ref, ws, bootstrap.HISTORY_DIR, sid,
        extra_instructions=profile.instructions,
        skills=profile.skills,
        mcp_servers=profile.mcp_servers,
        persist=False,
    )
    try:
        _apply_model_params(agent, model_ref, profile.effort or RT.effort)
        result = await agent.invoke_async(task)
        return str(result)
    finally:
        agent.shutdown()


def agent_for(sid: str):
    """取/建该会话的 Agent（构造时自动从 HISTORY_DIR 恢复历史）。"""
    ensure_agent()
    agent = RT.agents.get(sid)
    if agent is None:
        cfg = get_bot_config(sid)
        extra_tools: list[Any] = []
        if cfg.is_main:
            extra_tools = delegation.make_tools(cfg.roster, _run_delegated)
        model_ref = cfg.model or RT.model
        ws = Path(cfg.workspace) if cfg.workspace else bootstrap.WORKSPACE
        _, agent, _, pname = harness.build_agent(
            bootstrap.CFG, model_ref, ws, bootstrap.HISTORY_DIR, sid,
            extra_instructions=cfg.instructions,
            skills=cfg.skills,
            mcp_servers=cfg.mcp_servers,
            extra_tools=extra_tools,
            is_main=cfg.is_main,
            # 主会话默认挂跨会话记忆（文件库在 backend/memory/）；一次性委托 agent 不挂
            memory_dir=str(bootstrap.MEMORY_DIR))
        RT.agents[sid] = agent
        if model_ref == RT.model:
            RT.provider = pname
    return agent


def set_model(model_ref: str) -> str:
    """切服务端默认模型：校验新模型 → 丢弃所有会话 Agent（下次访问按新模型重建）。

    先 build_model 再改状态：模型配置非法（类型/base_url 等）时 RT 保持原样，不半途改状态。
    磁盘历史不受影响。
    """
    pname = harness.validate_target(bootstrap.CFG, model_ref)
    harness.build_model(bootstrap.CFG, model_ref)
    RT.model, RT.provider = model_ref, pname
    RT.effort = thinking.calibrate(bootstrap.CFG, RT.model, RT.effort)   # 新模型不支持当前档位时回落
    for sid in list(RT.agents):
        _drop_agent(sid)
    return pname


def _drop_agent(sid: str) -> None:
    """丢 Agent 时顺手 shutdown：MCP stdio 子进程要跟着收掉，别留孤儿。"""
    agent = RT.agents.pop(sid, None)
    if agent is None:
        return
    try:
        agent.shutdown()
    except Exception:
        log.debug("会话 %s 的 Agent shutdown 失败（忽略）", sid, exc_info=True)


def refresh_after_config_write() -> None:
    """provider/model 配置变更后：重读 TOML + 丢弃所有会话 Agent（懒重建，磁盘历史不受影响）。"""
    bootstrap.reload_config()
    for sid in list(RT.agents):
        _drop_agent(sid)


def reset_session(sid: str) -> None:
    """丢弃该会话的服务端内存状态（Agent、Bot 配置；磁盘历史保留）。"""
    _drop_agent(sid)
    RT.configs.pop(sid, None)


def get_bot_config(sid: str) -> BotConfig:
    """该会话的 Bot 配置（空 = 默认 harness 指令、无 skills / MCP）。"""
    return RT.configs.get(sid, BotConfig())


def set_bot_config(sid: str, config: BotConfig) -> bool:
    """设置/清空 Bot 配置；有变化就丢弃该会话 Agent，下一轮按新配置重建。

    返回是否真的发生了变化（同值不重建，避免无意义地丢掉内存里的 Agent）。
    """
    previous = get_bot_config(sid)
    if config == previous:
        return False
    if config.configured:
        RT.configs[sid] = config
    else:
        RT.configs.pop(sid, None)
    _drop_agent(sid)
    return True
