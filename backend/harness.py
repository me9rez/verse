"""harness 装配域 —— 模型 ref 解析、上下文预算、Strands 模型 + harness agent 构造。

全部是「收参数不读全局」的函数：cfg / workspace / history_dir / session_id 由调用方（runtime）传入，
这样纯逻辑（模型解析、预算换算）能离线断言，也让「装配用了哪些路径」在调用点一眼可见。

底座从 Microsoft Agent Framework 换成了 Strands Harness SDK（`strands_harness.create_harness`，
返回一个普通 `strands.Agent`）：
  - 会话按 session 一个 Agent，`SnapshotSessionManager` 落盘到 HISTORY_DIR，构造时自动恢复；
  - 工具只装配 read/write/edit（与旧版一致：没有 shell、没有 web），全部锁在 WorkspaceSandbox；
  - 记忆 / skills / environment 注入 / 后台任务 / 服务端缓存一律关掉：本仓库的 agent 是
    「终端里干活的编码 agent」，这些默认增强会引入额外的文件事实源与每轮 token 成本。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from strands.agent.agent import Agent
from strands.models import ModelInfo, ModelLimits
from strands.session import SnapshotSessionManager
from strands.storage import LocalFileStorage
from strands_harness import create_harness

from config import ConfigError, resolve_provider_key
from images import accepts as model_accepts_images
from projection import ProjectedOpenAIModel, ProjectedOpenAIResponsesModel
from sandbox import WorkspaceSandbox

DEFAULT_MAX_OUTPUT_TOKENS = 16_384   # max_context_size 配了但 max_output_size 没配时的输出预留

# harness 系统提示之后的领域块：工作区绝对路径必须告诉模型（文件工具只收绝对路径），语言跟随用户
INSTRUCTIONS = (
    "你是 Verse 终端里的编码 agent。工作区绝对路径：{workspace}。"
    "文件工具 read/write/edit 只接受绝对路径，请以工作区路径为前缀，且只能访问工作区内的路径。"
    "回答跟随用户使用的语言（用户写中文就用中文）。"
)


def resolve_model(cfg: dict[str, Any], model_ref: str) -> tuple[str, str, dict, dict]:
    """model ref（[models] 别名，或裸 model id）→ (provider 名, 真实 model id, provider 表, 模型表)。

    模型表是 load_config 应用过 overrides 的 effective 视图；裸 id 没有别名表，返回空 dict
    （向后兼容 model/set 传裸 id——绑到 default_model 所属 provider）。
    """
    mdef = cfg["models"].get(model_ref) or {}
    if not mdef:  # 裸 id：绑到 default_model 所属 provider（向后兼容 model/set 传裸 id）
        d = cfg["models"].get(str(cfg.get("default_model", "")))
        if d is None:
            raise ConfigError(f"default_model {cfg.get('default_model', '')!r} 不在 [models] 里（检查 config.toml）")
        pname, raw = str(d["provider"]), model_ref
    else:
        pname, raw = str(mdef["provider"]), str(mdef["model"])
    pdef = cfg["providers"].get(pname)
    if pdef is None:
        raise ConfigError(f"providers 里没有 {pname!r}（检查 config.toml / local.toml）")
    return pname, raw, pdef, mdef


def context_budget(mdef: dict[str, Any]) -> dict[str, int]:
    """Kimi 同款上下文三件套 → (有效窗口, 输出预留)。

    不配 max_context_size = 不启用上下文管理（context_manager=False）。
    其余语义与旧版一致：window = min(ctx, in + out)，输出缺省 16k——这样
    「输入预算」恰好是 min(max_input_size, ctx - out)，不会虚高过真实窗口。
    """
    max_ctx = int(mdef.get("max_context_size") or 0)
    if max_ctx <= 0:
        return {}
    max_out = int(mdef.get("max_output_size") or 0) or DEFAULT_MAX_OUTPUT_TOKENS
    max_in = int(mdef.get("max_input_size") or 0)
    window = min(max_ctx, max_in + max_out) if max_in > 0 else max_ctx
    return {"context_window": window, "max_output_tokens": max_out}


def validate_target(cfg: dict[str, Any], model_ref: str) -> str:
    """解析并校验「这个模型现在能不能用」→ provider 表名；启动/切模型时早失败。

    只做配置解析与 key 检查（不打网络），失败抛 ConfigError（→ -32000 中文原因）。
    """
    pname, _, pdef, _ = resolve_model(cfg, model_ref)
    if not resolve_provider_key(pdef):
        raise ConfigError(f"provider {pname!r} 没有 api_key（providers.{pname}.api_key 或其 env 子表）")
    return pname


def build_model(cfg: dict[str, Any], model_ref: str) -> tuple[Any, str, str, dict[str, Any]]:
    """按 model ref 造一个 Strands 模型实例 → (model, 真实 model id, provider 名, 模型表)。"""
    pname, raw, pdef, mdef = resolve_model(cfg, model_ref)
    api_key = resolve_provider_key(pdef)
    if not api_key:
        raise ConfigError(f"provider {pname!r} 没有 api_key（providers.{pname}.api_key 或其 env 子表）")
    # capabilities.image_in 门控的是「请求视图」而非请求成败：不支持图片的模型在
    # 请求发出前把图片投影为确定性文本占位符（projection.py），事实源只读、缓存稳定
    project_images = not model_accepts_images(cfg, model_ref)
    # Kimi 同款：模型级 base_url 优先于 provider 的（[models.x].base_url 覆盖 [providers.y].base_url）
    base_url = str(mdef.get("base_url") or pdef.get("base_url") or "")
    budget = context_budget(mdef)
    info = ModelInfo(limits=ModelLimits(
        context_window=budget.get("context_window"),
        max_output_tokens=budget.get("max_output_tokens"),
    ))
    common: dict[str, Any] = {
        "client_args": {"api_key": api_key, "base_url": base_url or None},
        "model_id": raw,
        "model_info": info,
    }
    if str(pdef.get("type", "openai")).lower() == "openai_responses":
        return ProjectedOpenAIResponsesModel(project_images=project_images, **common), raw, pname, mdef
    return ProjectedOpenAIModel(project_images=project_images, **common), raw, pname, mdef


def build_agent(cfg: dict[str, Any], model_ref: str, workspace: Path, history_dir: Path,
                session_id: str) -> tuple[Any, Agent, str, str]:
    """按 model ref + session 造一个 harness agent（一个 session 一个 Agent）。

    Strands 的会话是「Agent 自带的历史 + SnapshotSessionManager」：构造时按 session_id
    从 HISTORY_DIR 恢复最新快照，之后每条消息落盘。切换模型 = 丢弃这些 Agent 重建，
    对话历史仍在磁盘快照里。
    """
    model, raw, pname, mdef = build_model(cfg, model_ref)
    budget = context_budget(mdef)
    try:
        session_manager = SnapshotSessionManager(
            session_id,
            storage=LocalFileStorage(str(history_dir)),
            save_latest_on="message",
        )
    except ValueError as exc:   # 快照管理器拒收的 sid（路径分隔符等）→ 统一中文配置错误
        raise ConfigError(f"非法 session id {session_id!r}：{exc}") from exc
    agent = create_harness(
        model=model,
        instructions=INSTRUCTIONS.format(workspace=workspace),
        # 只留文件三件套：本仓库不给 agent shell / web / 子 agent（工具越少，事件面越稳）
        builtin_tools=["read", "write", "edit"],
        builtin_plugins=[],          # environment 插件每轮注入日期/AGENTS.md，且要 shell 探针
        background_tasks=False,
        caching=False,               # 任意 OpenAI 兼容端点，服务端缓存不可假设
        context_manager="auto" if budget else False,
        session=session_manager,
        skills=False,
        memory=False,
        sandbox=WorkspaceSandbox(workspace),
        callback_handler=None,       # 默认 handler 会往 stdout 打印流式文本，污染后端日志
        name="verse-agent",
    )
    return model, agent, raw, pname
