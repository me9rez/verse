# Verse 架构设计：TUI + Strands Harness SDK 唯一后端

> 方向决策文档。生效日期：2026-09-24（2026-12-05 底座从 Microsoft Agent Framework 换成 Strands Harness SDK）。
> 两条铁律：**① 本仓库是唯一 agent 后端**（`backend/`，Python）；**② 以后所有 agent 能力统一用
> Strands Harness SDK（`strands-harness`）开发**——不再在 TypeScript 侧新增任何 agent 逻辑。
> 方向调整时先改本文档的结构并确认，再动代码。

## 1. 背景与动机

本仓库原本有四条会话实现（原 `src/agent/`，现 `src/session/`）：`mock`（离线剧本）、`live`（裸 SSE 纯文本）、
`ai`（Vercel AI SDK 本地工具循环）、`rpc`（远端 agent 后端）。其中 `ai` 路把工具循环、
历史管理、上下文恢复都写在 TypeScript 里，每加一个 agent 能力就要在 TS 侧重写一遍；
且与 Python 生态（harness：工具循环/上下文压缩/会话持久化/技能与 MCP）能力差距越拉越大。

合并决策：

- 把 Python 侧的 RPC 服务（原 `workbuddy_data/file-history-demo`）迁入本仓库 `backend/`，
  单仓同时拥有前端与后端；
- `rpc` 成为**唯一真实 agent 后端**：所有真实模型调用、工具执行、历史持久化都发生在
  `backend/`，且全部构建在 Strands Harness SDK 之上；
- TypeScript 侧退回它擅长的：渲染、键盘/版面、会话编排（落盘转写、切换、重放）。

## 2. 目标架构

```
┌─ vue-tui-demo（单仓）─────────────────────────────────────────────┐
│                                                                  │
│  src/  TUI（TypeScript，纯客户端）                                │
│    cli/terminal.ts ── pnpm dev -- --rpc ──┐                      │
│    ui/（App.ts 装配 + hooks/ + components/）                      │
│    session/rpc.ts ──────────────────┼── AgentSession 接缝        │
│    test/rpc.test.ts（无头端到端）     │                           │
│                                      │ JSON-RPC 2.0 over WebSocket│
│  backend/  Agent 后端（Python）       │ ws://127.0.0.1:8765       │
│    rpc_server.py ◀───────────────────┘                           │
│      ├─ create_harness（Strands Harness SDK，唯一 agent 底座）      │
│      │    ├─ read/write/edit 文件工具（WorkspaceSandbox 锁工作区）   │
│      │    └─ SnapshotSessionManager → backend/history/session/<sid>/│
│      ├─ provider 装配：wb2api(cn:hy3) 默认，openai 兼容可切换        │
│      └─ tests/（pytest：protocol/agent/switch/config）            │
│                                                                  │
│  docs/architecture.md（本文档）                                    │
└──────────────────────────────────────────────────────────────────┘
                      │
                      ▼ OpenAI 兼容端点（key 只在后端进程内，绝不下发前端）
              wb2api 127.0.0.1:7863 · cn:hy3
```

分层职责（单向依赖，与现有 `test → ui → session → transcript → core` 规则叠加）：

| 层 | 职责 | 禁止 |
|---|---|---|
| `src/` TUI | 渲染、键盘、会话落盘/切换/重放、协议客户端 | 不实现工具、不拼上下文、不直接调模型 API |
| `backend/` RPC | 协议分发、并发/取消、事件映射 | 不含任何界面概念（行/分组/折叠） |
| `backend/` agent 层 | Strands Harness SDK 组装、工具、历史 | 不感知 WebSocket（只产出事件） |
| provider 端点 | 模型推理 | —— |

## 3. 仓库布局（合并后）

```
vue-tui-demo/
  src/                    # TUI（不变，接缝 AgentSession 的四个实现）
  backend/                # ★ 新增：唯一 agent 后端
    pyproject.toml        # uv 项目：strands-harness[openai] + websockets
    rpc_server.py         # ★ 入口：docstring 指针 + bootstrap.init() + 启动校验 + __main__
    rpc_protocol.py       # 协议 SSOT docstring + 错误码常量 + 方法清单 + Conn（每连接串行发送）
    bootstrap.py          # 配置装载转发 / 路径解析 / 日志 / 幂等 init()（唯一 chdir 处）
    harness.py            # 模型 ref 解析 + 上下文预算 + Strands 模型/harness 装配
    thinking.py           # 思考档位（纯函数）      images.py    图片校验与能力门控（纯函数）
    modes.py              # plan/execute 指令（纯函数） projection.py 图片请求投影（纯函数）
    sandbox.py            # WorkspaceSandbox：文件工具只能碰 WORKSPACE
    runtime.py            # RT 单实例状态 + 每会话 Agent 复用（历史/模式跨轮）
    turn.py               # 一轮执行 + Strands 流事件→协议事件（MAX_RUN_SECONDS）
    methods_agent.py      # agent/chat · agent/cancel · agent/reset
    methods_model.py      # model/set · thinking/get · thinking/set
    methods_session.py    # mode/get · mode/set
    methods_config.py     # config/get · initialize · ping
    dispatch.py           # 方法表 + 连接级约束（-32003 忙门）  server.py  连接循环 + serve
    tests/                # pytest（conftest + rpc_helpers + test_*.py）
      test_rpc_protocol.py # 协议级 30 断言（握手/config/get/错误/model/mode/thinking/images，真模型）
      test_rpc_agent.py    # agent 轮次 11 断言（流式/上下文/工具/cancel/带图投影，真模型）
      test_switch.py       # 会话语义 6 断言（切换/隔离/重启恢复，真模型）
      test_config.py       # 配置 35 断言（离线）    test_projection.py  投影 17 断言（离线）
      test_unit_*.py       # 纯域离线 47 断言（协议常量与信封/图片/思考档位/模型解析与压缩预算/导入纯净性）
    repro_cancel.py       # 取消路径的聚焦复现工具
    history/              # 运行时数据：每 session 一个 JSONL（gitignore）
    .venv/                # uv 环境（gitignore）
  docs/architecture.md    # 本文档
  .agent-sandbox/         # agent 工具工作区（gitignore，= gateway.workspace 默认值）
```

启动：

```bash
pnpm backend              # = cd backend && uv run python rpc_server.py（首次先 uv sync）
pnpm dev -- --rpc         # TUI 接上；或 tui.toml 设 agent = "rpc"；或进 TUI 后敲 /rpc
```

**模块布局（按功能域拆分，2026-09-27）**：`rpc_server.py` 只是入口（docstring 指针 + 启动装配），
协议壳在 `rpc_protocol.py`、引导在 `bootstrap.py`、装配在 `harness.py`、纯域在 `thinking.py`/`images.py`、
状态在 `runtime.py`、轮次在 `turn.py`、方法按协议域分在 `methods_*.py`、分发与传输在 `dispatch.py`/`server.py`。
依赖单向无环，详见 §6。

## 4. 协议层（JSON-RPC 2.0 over WebSocket）

完整协议以 `backend/rpc_protocol.py` 模块 docstring 为唯一权威来源（single source of truth），
本文只给骨架与演化规则。改协议 = 先改那份 docstring 与 `METHODS`/错误码常量，再改 `methods_*.py`。

### 4.1 方法

| 方法 | 类型 | 语义 |
|---|---|---|
| `agent/chat` | 请求 | 发一轮。**流式 = 事件通知在前、终态响应在后**（JSON-RPC 规范无流式语义，这是选定的模式） |
| `agent/cancel` | 请求 | 取消该 session 进行中的轮次；应答 `{cancelled:bool}`；被取消的 chat 另收 `-32001` |
| `agent/reset` | 请求 | 丢弃服务端内存会话状态（Agent 与模式；磁盘历史保留） |
| `model/set` | 请求 | 切服务端默认模型 = 校验新模型配置 + 丢弃内存里的会话 Agent（下次访问按新模型重建；磁盘历史保留）；`{model,provider,rebuilt}`；轮次进行中拒绝 `-32003`、空值 `-32602`。客户端显示的 model 以 `initialize.result.model` 为权威，连上即握手回填 |
| `mode/get` | 请求 | 读该会话模式 `{session,mode}`（plan\|execute，默认取 config 的 `default_mode`） |
| `mode/set` | 请求 | 切该会话 plan/execute `{session,mode}` → `{mode,previous,changed,notify}`；指令级切换，下一轮把模式指令注入用户消息，changed=true 时带一次性 `[Mode changed]`；同值不重发、非法值/空参数 `-32602`。UI 经 Shift+Tab 触发，状态栏独立模式段显示 |
| `initialize` / `ping` | 请求 | 能力发现 / 存活探测 |

### 4.2 事件（`agent/event` 通知，无 id）

`thinking_delta` · `thinking_end` · `tool_start` · `tool_line` · `tool_end` · `answer_delta`

与前端 `TurnSink` 一一对应——**事件模型即 UI 语义**，这是前后端的契约。

### 4.3 错误码

`-32700` 解析 · `-32600` 非法请求 · `-32601` 方法不存在 · `-32602` 参数非法 ·
`-32000` 模型调用失败 · `-32001` 已取消 · `-32003` 该会话上一轮还在跑

### 4.4 兼容性规则（协议演化必须遵守）

1. **只加不改**：新事件类型可以加（客户端必须忽略未知 type），已有字段语义不改；
2. **一轮恰好一个终态**（result 或 error），客户端据此结束 `respond()`——任何新路径不得破坏；
3. 终态前可以推任意多事件；事件可能缺席（如 `thinking_*`，见 §6.2）；
4. `initialize.result.methods` 是能力发现入口，客户端可据此判断服务端版本。

## 5. 会话层与数据模型

### 5.1 接缝不变

前端仍通过 `AgentSession`（`respond/snapshot/restore/kind`）消费后端——切换/落盘逻辑零改动。

| kind | 处置 | 依据 |
|---|---|---|
| `rpc` | **主力**：唯一真实 agent 后端 | 本次合并的目标 |
| `mock` | **永久保留**：离线测试夹具，不是 agent 后端 | `pnpm smoke` 断言依赖；无 key 也能跑 |

> `live` / `ai` 两条实现已于 2026-09-24 **删除**（连同 `live-check` / `agent-check` 套件、
> `ai`/`@ai-sdk/*`/`zod` 依赖、live/base-url/model/api-key 系前端环境变量）；
> `SessionKind` 同步收紧为 `'mock' | 'rpc'`，旧落盘会话文件里的 `live`/`ai` kind 会被跳过
> （文件保留在磁盘，只是不再出现在 `/sessions` 列表）。见 §11。

### 5.2 双层持久化

```
前端 .verse-sessions/<id>.json                 # 转写（行级重放）、kind、agentState={sid}
后端 backend/history/session/<sid>/...         # 对话历史（Strands SnapshotSessionManager 快照）
```

- `snapshot()={sid}` / `restore()` 读回 sid：**重启 TUI 后 `/open` 接回服务端上下文**（已实测）；
- 同连接换 `session` 参数即切换历史，互不污染（已实测 6/6）；
- 服务端重启：历史从磁盘快照读回（已实测；每次 Agent 构造时自动恢复）；
- 会话状态（Agent 历史、模式）在内存里按 sid 缓存；plan/execute 是 `RT.modes` 的进程内值，
  **不跨服务端重启**（已知边界，重启后回 `default_mode`）。

## 6. 后端内部架构

### 6.0 模块边界（按功能域拆分，2026-09-27）

| 模块 | 职责 | 约束 |
|---|---|---|
| `rpc_server.py` | 入口：docstring 指针 + `bootstrap.init()` + 启动装配 + `__main__` | 不再放业务逻辑 |
| `rpc_protocol.py` | 协议 SSOT docstring + 错误码常量 + `METHODS` + 信封构造 + `Conn`（每连接串行发送） | 不 import 方法/装配模块 |
| `bootstrap.py` | 配置装载转发、路径解析、日志、幂等 `init()` | 不含协议与 agent 逻辑；**唯一 chdir/建目录处** |
| `harness.py` | `resolve_model` / `context_budget` / `build_model` / `build_agent`（Strands） | 不读模块全局（cfg/workspace/history/sid 收参数） |
| `thinking.py` / `images.py` / `modes.py` / `projection.py` | 思考档位、图片校验、plan/execute 指令、图片请求投影（纯函数） | 导入期无副作用（不建目录、不 chdir、不打网络） |
| `sandbox.py` | `WorkspaceSandbox`：文件工具的路径边界（拒绝越出 WORKSPACE/符号链接逃逸） | 不提供命令执行 |
| `runtime.py` | `RT` 单实例状态（模型/provider/档位/每会话 Agent/模式） | 不感知 WebSocket |
| `turn.py` | 一轮执行 + Strands 流事件→协议事件（`MAX_RUN_SECONDS`） | 不做分发、不判忙 |
| `methods_agent/model/session/config.py` | 每个 JSON-RPC 方法一个处理器，按协议域分四个文件 | 不 import `dispatch`/`server` |
| `dispatch.py` | 方法表 `HANDLERS` + 分发 + 连接级约束（agent/chat 需 id、-32003 忙门） | 不含方法语义 |
| `server.py` | 连接循环、信封层错误码（-32700/-32600）、`serve` | — |

依赖方向：`rpc_server → server → dispatch → methods_* → {turn, runtime} → harness → {bootstrap, config, projection, sandbox}`，
`rpc_protocol` 只被只读引用。**两条不变量**：`bootstrap.init()` 是唯一换 cwd 的地方（`WORKSPACE` 是文件/命令工具的根，
漏调会让相对路径落到仓库根）；`runtime.RT` 是唯一可变状态写点（切模型只有 `set_model()` 一个出口）。
`backend/tests/test_unit_purity.py` 用子进程守着第一条；`rpc_protocol.METHODS` 与 `dispatch.HANDLERS` 的一致性由
`test_unit_protocol.py` 守着。

### 6.1 装配（唯一入口）

```python
model = ProjectedOpenAIModel(              # 或 ProjectedOpenAIResponsesModel（provider.type）
    project_images=not model_accepts_images(cfg, model_ref),
    model_id=raw, client_args={"api_key": api_key, "base_url": base_url},
    model_info=ModelInfo(limits=ModelLimits(context_window=..., max_output_tokens=...)),
)
agent = create_harness(
    model=model,
    instructions=INSTRUCTIONS,
    builtin_tools=["read", "write", "edit"],                 # 没有 shell / web / subagent
    builtin_plugins=[], background_tasks=False, caching=False,
    context_manager="auto" if context_budget(mdef) else False,
    session=SnapshotSessionManager(sid, storage=LocalFileStorage(HISTORY_DIR),
                                   save_latest_on="message"),
    skills=False, memory=False,
    sandbox=WorkspaceSandbox(WORKSPACE),                      # 文件工具的唯一边界
    callback_handler=None,                                    # 别往 stdout 打流式文本
)
```

### 6.2 Strands 流事件 → 协议事件（探针校准）

| `agent.stream_async` 事件（dict 形状） | 协议事件 | 备注 |
|---|---|---|
| `{"data": str}`（TextStreamEvent） | `answer_delta` | 增量拼接即终态 `result.text`；无增量时用 `AgentResult` 文本兜底 |
| `{"reasoningText": str, "reasoning": True}` | `thinking_delta` | **cn:hy3 不产思考，事件必然缺席**——前端必须兼容没有 thinking 的轮次 |
| `{"type": "tool_use_stream", "current_tool_use": {...}}` | 参数 JSON 解析成功→`tool_start` | 半截 JSON 先攒着；零参数工具在 assistant 消息落地时补发 |
| `{"message": {"role": "user", "content": [{"toolResult": ...}]}}` | `tool_line` + `tool_end` | 结果文本截断 4000；`status=success` → `ok` |
| `{"message": {"role": "assistant", ...}}` | `thinking_end` | 每次模型消息收尾思考块 |
| `{"result": AgentResult}` | 终态 `result.usage` | `metrics.agent_invocations[-1].usage` → 前端 usage 键（input/output/total/cache_read/cache_creation） |

### 6.3 并发模型

- 一条 WebSocket = 一个接收循环；每个 `agent/chat` 起独立 asyncio task（`tasks[session]`），
  所以请求进行中仍能收到 `cancel`/`busy 判断`；
- 同 session 忙时新 chat 直接 `-32003`（防同会话并行写历史）；
- 发送用每连接 `asyncio.Lock` 串行化，事件与终态不会交错损坏帧；
- 单轮超时 300s → `-32000`；连接断开时取消该连接的全部任务。

## 7. 扩展指南：以后 agent 能力怎么加

**唯一入口在 `backend/`。** 三类扩展的标准路径：

| 想加什么 | 改哪里 | 不改哪里 |
|---|---|---|
| 新工具（如浏览器、SQL） | `harness.build_agent(...)` 里的 `create_harness` 参数：`builtin_tools`（Strands 自带）或 `tools=[...]`（自建 `@tool`） | 协议、前端（工具行自动出现） |
| 新模型/新 provider | `config.toml` 的 `[providers."…"]` / `[models."…"]` 表（`config/get` 自动下发） | 协议、事件模型 |
| 新交互能力（如人工审批、diff 预览） | 新事件 type + `rpc_protocol.py`（事件/错误码）+ 一个 `methods_*.py` 处理器 + `dispatch.HANDLERS` 注册 | 已有字段/终态语义（只加不改，§4.4） |
| 新 JSON-RPC 方法 | `methods_*.py` 加处理器 + `dispatch.HANDLERS` 注册 + `rpc_protocol.METHODS` 同步 | 已有方法语义（`test_unit_protocol` 守两者一致） |
| 新会话后端（如多 agent 编排） | Strands Harness SDK 层实现后仍经同一协议暴露 | 前端接缝 `AgentSession` |

明确禁止：

- ❌ 在 `src/` 写工具执行、上下文拼接、提示词管理——这些是 Strands Harness SDK/harness 的职责；
- ❌ 绕过 `backend/` 从前端直连模型端点（`live` 路即因此删除）；
- ❌ 在协议里传 provider 密钥（key 只存在于后端 `config.toml` 与后端进程，`config/get` 只回 `***set***`）；
- ❌ 引入第二个后端进程或第二套会话存储。

新增能力的验收口径（与现有套件同标准）：**协议级断言（backend test_*）+ 无头端到端断言
（根 `test/` + `backend/tests/`）双侧都有，断言建立在真实字节/真实文件上，不接受"函数被调用过"。**

## 8. 配置（三份 TOML，Kimi Code 同款格式）

**环境变量方案已于 2026-09-24 废除**（`VT_*` / `AGENT_RPC_*` / `.env` 全部删除）。配置的唯一读取者是
`backend/config.py`（Python gateway），前端经 `config/get`（JSON-RPC 2.0）拿脱敏视图。

| 文件 | 内容 | 合并规则 |
|---|---|---|
| `~/.verse/config.toml` | `default_model` / `[gateway]`（host/port/workspace/history）/ `[providers."…"]` / `[models."…"]` | 基底 |
| `~/.verse/tui.toml` | `agent` / `speed` / `persist` / `session_dir` / `debug_input` / `[shot]` / `[check]` | 独立文件 |
| `<repo>/.verse/local.toml` | 项目级覆盖（同 schema） | 深合并覆盖前两者 |

- 唯一环境变量 `VERSE_HOME`：整体换数据目录（对标 Kimi `KIMI_CODE_HOME`）。
- 一次性覆盖用 CLI flag：`--rpc/--mock`、`--speed`、`--url`、`--continue`、`--session`、`--debug-input`。
- 坏 TOML 只警告 + 回退默认；无 key 启动不崩（惰性装配，首次真实调用时报 -32000 中文错误）。
- 例文件：`docs/config.example.toml` / `docs/tui.example.toml`；测试：`pnpm config-test`（9 函数 23 断言）。

## 9. 安全边界

1. 服务只绑 `127.0.0.1`；改 `0.0.0.0` 前必须先加认证（当前协议**无鉴权**，是本机回环假设的一部分）；
2. 密钥单向流动：`config.toml` → 后端进程 → provider，日志/协议/前端三个出口都不出现（`config/get` 只回 `***set***`）；
3. agent 文件/命令工具限定在 `WORKSPACE`；会话文件是明文（gitignore），别让 agent 把敏感内容写进对话；
4. `history/` 与 `.verse-sessions/` 均已 gitignore。

## 10. 验证与验收（实测，2026-09-24）

| 套件 | 覆盖 | 断言 | 结果 |
|---|---|---|---|
| `backend/tests/test_rpc_*.py` | 握手/config/get/流式/跨轮上下文/工具事件/取消/错误码/model/mode（pytest） | 24 | **24/24** |
| `backend/tests/test_switch.py` | 会话切换/隔离/重连恢复（pytest） | 6 | **6/6** |
| `pnpm rpc` | TUI↔后端真实链路（真实模型） | 6 | **6/6** |
| `pnpm smoke` | mock 渲染链路（vitest，回归，离线） | 27 | PASS |
| `pnpm sessions` | 会话落盘/重放（vitest，回归） | 24 | **24/24** |
| `pnpm test:backend` | pytest 全量（20 函数） | 53 | **53/53** |
| `pnpm typecheck` | `tsc -p`（`src/probes/complete.ts` 的既有报错为仓库遗留，与本方向无关） | — | 本次改动 0 错 |

### 10.1 模块拆分后复测（2026-09-27，实测）

| 套件 | 覆盖 | 结果 |
|---|---|---|
| `pnpm test:backend` | pytest 全量（含纯域离线单测；agent/switch 打真模型） | PASS |
| `pnpm config-test` | 配置域 11 函数 35 断言（离线） | **11/11** |
| `pnpm rpc` | TUI↔后端真实链路（真模型） | PASS |
| `pnpm typecheck` | `tsc -p tsconfig.json` | 0 错 |
| `pnpm typecheck:backend` | pyright（全部后端模块 + tests） | 0 错 |
| `pnpm lint:backend` | ruff | 0 错 |
| `uv run pytest tests/test_unit_*.py -q` | 纯域离线单测（协议常量与信封 / 图片 / 思考档位 / 模型解析与上下文预算 / 流事件映射 / 导入纯净性） | 全绿（不联网） |

## 11. 迁移状态与待决策

**已完成（本方向的验收项）**：

- [x] 后端迁入 `backend/`，`pnpm backend` 一键起（uv 管依赖，独立 venv）
- [x] 前端 `pnpm dev -- --rpc` / `/rpc` 为真实 agent 唯一入口；协议测试与端到端全绿
- [x] 三处合并回归修复并有断言覆盖：cancel 应答 + -32001、同会话忙守卫 -32003、测试随机 sid（防历史跨次污染）
- [x] 本 `docs/architecture.md` 成为方向的 single source of truth
- [x] **删除 `live`/`ai` 两条会话实现**（2026-09-24）：`liveSession.ts`/`aiSdkSession.ts`/
      `live-check.ts`/`agent-check.ts`/`debug-agent.ts` 删除，`ai`+`@ai-sdk/openai-compatible`+
      `zod` 依赖移除，`/live` `/ai` 命令与 live 系环境变量清理，README 同步；
      验收：全仓 typecheck 0 错、smoke/sessions/rpc/shot 全绿、README 无残留引用
- [x] **`SessionKind` 收紧为 `'rpc' | 'mock'`**（2026-09-24）：旧 `live`/`ai` kind 的
      `.verse-sessions` 文件被校验器跳过（磁盘文件不删）
- [x] **配置迁移：env → 三份 TOML**（2026-09-24）：`VT_*`/`AGENT_RPC_*`/`.env` 全废，
      gateway `config.py` 独占读取 + `config/get` 下发，`env.ts`/`env-check.ts`/`.env.example`
      删除；无 key 启动改惰性装配；验收：typecheck 0 错、smoke/sessions/complete/shot/两套
      backend 测试（24+6）/`pnpm rpc` 全绿、全仓 grep 无业务环境变量残留

**待决策（不在本次范围，需单独排期）**：

1. 协议加鉴权（若未来要离开本机回环）；
2. plan/execute 模式的跨服务端重启持久化（现在存在 `RT.modes`，重启回 `default_mode`）——按需求再做；
3. 是否给旧 `live`/`ai` 会话文件做一次性 kind 迁移（当前选择跳过而非改写：转写仍可手工查阅）。

**已知边界（不修，记录在案）**：

- 旧 kind=`live`/`ai` 的会话不出现在 `/sessions` 列表（校验器跳过，文件保留在磁盘）；
- `thinking_*` 事件在 cn:hy3 下必然缺席（端点不返回思考字段）；端点若返回 `reasoning_content`，
  Strands 的 OpenAIModel 会映射成 `reasoningText` 增量，前端照旧消费；
- 后端历史格式跟着 Strands 走（快照 JSON，`backend/history/session/<sid>/...`），
  旧版 `backend/history/<sid>.jsonl` 不再读取——需要旧对话时按文本手工查阅。

## 12. 演进记录

| 日期 | 变更 |
|---|---|
| 2026-09-24 | 方向确立：单仓 + Agent Framework 唯一后端；`file-history-demo` 迁入 `backend/`；本文档建立 |
| 2026-09-24 | 删除 `live`/`ai` 后端与依赖，`SessionKind` 收紧为 `'mock' \| 'rpc'`——TS 侧不再有任何 agent 实现 |
| 2026-09-27 | `backend/rpc_server.py`（714 行）按功能域拆成 12 个模块（协议壳 `rpc_protocol` / 引导 `bootstrap` / 装配 `harness` / 纯域 `thinking`+`images` / 状态 `runtime` / 轮次 `turn` / 方法 `methods_*` / 分发 `dispatch` / 传输 `server`）；协议 SSOT 移到 `rpc_protocol.py`；新增纯域离线单测 18 条（含导入纯净性守则），行为零变化 |
| 2026-12-05 | agent 底座换为 **Strands Harness SDK**（`strands-harness`）：一个 session 一个 `strands.Agent` + `SnapshotSessionManager` 快照历史（`backend/history/session/<sid>/`）；工具收敛为 `read`/`write`/`edit` 并走 `WorkspaceSandbox`（守原 workspace 边界）；图片投影改挂 `format_request`/`_format_request`；plan/execute 改成逐轮指令注入（协议不变）；`chunk→事件` 映射按实跑探针重写。协议、事件、状态栏 usage 键全部保持不变 |
