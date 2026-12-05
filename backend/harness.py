"""harness 装配域 —— 模型 ref 解析、上下文预算、Strands 模型 + harness agent 构造。

全部是「收参数不读全局」的函数：cfg / workspace / history_dir / session_id 由调用方（runtime）传入，
这样纯逻辑（模型解析、预算换算）能离线断言，也让「装配用了哪些路径」在调用点一眼可见。

底座从 Microsoft Agent Framework 换成了 Strands Harness SDK（`strands_harness.create_harness`，
返回一个普通 `strands.Agent`）：
  - 会话按 session 一个 Agent，`SnapshotSessionManager` 落盘到 HISTORY_DIR，构造时自动恢复；
  - 工具开放 harness 全套：shell / read / write / edit / web_fetch / web_search(Exa) /
    programmatic_tool_caller / subagent + todos 插件；文件操作锁在 WorkspaceSandbox，shell 默认 cwd 工作区；
  - 记忆 / environment 注入 / 后台任务 / 服务端缓存默认关掉；Skills / MCP 只在 Bot 显式配置时开启。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, cast

from strands.agent.agent import Agent
from strands.models import ModelInfo, ModelLimits
from strands.session import SnapshotSessionManager
from strands.storage import LocalFileStorage
from strands.vended_plugins.skills import Skill as AgentSkill
from strands.vended_plugins.todos import Todos
from strands_harness import create_harness

from botconfig import SkillSpec
from config import ConfigError, resolve_provider_key
from images import accepts as model_accepts_images
from projection import ProjectedOpenAIModel, ProjectedOpenAIResponsesModel
from sandbox import WorkspaceSandbox

DEFAULT_MAX_OUTPUT_TOKENS = 16_384   # max_context_size 配了但 max_output_size 没配时的输出预留

# harness 系统提示之后的领域块：工作区绝对路径必须告诉模型（文件工具只收绝对路径），语言跟随用户。
# 定位 Personal Agent（偏个人助理）：日常事务、查资料、整理文件、写代码都接，语气自然简短；
# 工作区边界与语言规则是硬约束，Bot 角色（见 build_agent）追加在其后，不覆盖它们。
INSTRUCTIONS = """\
你是 Verse 里的 Personal Agent——用户的贴身个人助理，不只是编码工具。
日常聊天、安排待办、查资料、整理信息与文件、写代码都接；先弄清意图，能自己查证就不反问，不问空问题。
做事直接动手：小步执行、随时汇报进度、做完给结论；删除/覆盖等不可逆操作先说清影响再做。
回答跟随用户使用的语言（用户写中文就用中文）。语气自然像朋友，简短直接，不堆客套。

硬边界：工作区绝对路径是 {workspace}。文件工具 read/write/edit 只接受绝对路径，
必须以该路径为前缀，且只能访问工作区内的路径。"""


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
                session_id: str, extra_instructions: str = "",
                skills: tuple[SkillSpec, ...] = (), mcp_servers: dict[str, dict[str, Any]] | None = None,
                ) -> tuple[Any, Agent, str, str]:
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
    instructions = INSTRUCTIONS.format(workspace=workspace)
    extra = extra_instructions.strip()
    if extra:
        # 桌面端的 Bot 角色（Chief of staff / Reviewer …）：只追加在固定领域指令之后，
        # 不替换工作区边界与语言规则；上限由 session/configure 把守。
        instructions = f"{instructions}\n\n[Bot 角色]\n{extra}"
    # Skills 用内联对象（不读文件，避免绕过 sandbox）；MCP 由 create_harness 连接并发现工具。
    skill_objs = [
        AgentSkill(name=s.name, description=s.description, instructions=s.instructions)
        for s in skills
    ]
    agent = create_harness(
        model=model,
        instructions=instructions,
        # 开放 harness 全套内置工具；web_search 走 Exa（任意 OpenAI 兼容模型都能用），
        # 映射写法保留默认 8 个工具，不额外开启 environment 注入。
        builtin_tools={"web_search": "exa"},
        builtin_plugins=[],          # environment 注入关闭；todos 用 SDK 插件显式装配
        plugins=[Todos()],           # 额外给模型 todo_write，便于多步任务跟踪
        background_tasks=False,
        caching=False,               # 任意 OpenAI 兼容端点，服务端缓存不可假设
        context_manager="auto" if budget else False,
        session=session_manager,
        skills=cast(Any, skill_objs or False),
        mcp_servers=cast(Any, mcp_servers or None),
        memory=False,
        sandbox=WorkspaceSandbox(workspace),
        callback_handler=None,       # 默认 handler 会往 stdout 打印流式文本，污染后端日志
        name="verse-agent",
    )
    return model, agent, raw, pname
