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
from dataclasses import dataclass, field
from typing import Any

import bootstrap
import harness
import thinking
from botconfig import BotConfig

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
    """惰性校验：配置/密钥可用即可（首个 chat 会真正建 Agent，失败 → -32000）。"""
    # cwd 必须是工作区：文件工具的相对路径都落在 WORKSPACE（init 幂等，重复调用无害）
    bootstrap.init()
    if not RT.provider:
        RT.provider = harness.validate_target(bootstrap.CFG, RT.model)
        RT.effort = thinking.calibrate(bootstrap.CFG, RT.model, RT.effort)


def agent_for(sid: str):
    """取/建该会话的 Agent（构造时自动从 HISTORY_DIR 恢复历史）。"""
    ensure_agent()
    agent = RT.agents.get(sid)
    if agent is None:
        cfg = get_bot_config(sid)
        _, agent, _, pname = harness.build_agent(
            bootstrap.CFG, RT.model, bootstrap.WORKSPACE, bootstrap.HISTORY_DIR, sid,
            extra_instructions=cfg.instructions,
            skills=cfg.skills,
            mcp_servers=cfg.mcp_servers)
        RT.agents[sid] = agent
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
