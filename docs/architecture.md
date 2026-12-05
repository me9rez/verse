# Verse 架构：桌面端 + Strands Harness 后端

本文说明 Verse 的分层、协议、会话与工具边界。**协议字段的权威定义在
`backend/rpc_protocol.py` 的模块 docstring**；本文讲“为什么这样拆”和“改东西该落在哪”。

项目只保留一个前端：`desktop/`（MyGo + Vue 3）。TUI 模式已删除，不再有 `src/` 终端客户端。

## 1. 总览

```
┌─ desktop/ ───────────────────────────────────────────────┐
│  MyGo（Go + 系统 webview）                                  │
│    main.go      窗口/菜单/后端自启/退出回收                  │
│    index.html   Vue 入口                                   │
│    src/         App.vue · state.ts · rpc.ts · bots.ts      │
│    src/components/  BotAvatar / BotDialog / 消息与工具卡片   │
│    src/styles.css  Grok Bot 风格主题                       │
└──────────────────────────┬───────────────────────────────┘
                           │ JSON-RPC 2.0 over WebSocket
                           │ ws://127.0.0.1:8765
┌─ backend/ ───────────────▼───────────────────────────────┐
│  rpc_server.py       入口 + 传输循环                        │
│  rpc_protocol.py     协议 SSOT（信封/错误码/Conn）           │
│  dispatch.py         方法注册表                             │
│  methods_*.py        initialize/config/agent/model/mode/... │
│  turn.py             一轮执行；Strands 事件 → 协议事件       │
│  runtime.py          RT：模型/provider/档位/每会话状态       │
│  harness.py          create_harness 装配（模型/工具/Skills/MCP）│
│  botconfig.py        Bot 配置纯域校验                        │
│  sandbox.py          WorkspaceSandbox：文件边界 + 命令 cwd    │
│  history/session/    SnapshotSessionManager 快照             │
└───────────────────────────────────────────────────────────┘
```

三条方向约束：

1. agent 能力只在 `backend/` 开发；桌面端只做渲染与协议客户端。
2. `rpc` 是唯一真实后端；没有前端 mock 会话。
3. 纯域模块导入期无副作用（不 chdir、不建目录、不打网络），`bootstrap.init()` 是唯一 chdir 点。

## 2. 启动与握手

1. `desktop/main.go` 先探测 `127.0.0.1:8765`；没起则从 `backend/` 启动 `uv run python rpc_server.py`
   或 `.venv` 里的 Python。
2. 页面加载后 `rpc.ts` 连 WebSocket，依次调用 `initialize`、`config/get`、`theme/list`。
3. `config/get` 返回脱敏配置（`api_key` 只会是 `***set***` 或空串）和实际读到的 TOML 路径。
4. 断线自动重连；重连后会话仍按同一 `session` 恢复。

## 3. 一轮对话

```
send(prompt)
  → 若 Bot 配置变化：session/configure(instructions, skills, mcp_servers)
  → agent/chat({session, prompt, images?})
  → 后端 runtime.agent_for(session)
       ├─ 已有 Agent：复用
       └─ 没有：SnapshotSessionManager 恢复历史 → create_harness(...)
  → agent.stream_async()
       ├─ {"data"}                    → answer_delta
       ├─ {"reasoningText",...}       → thinking_delta
       ├─ tool_use_stream             → tool_start
       ├─ toolResult                  → tool_line
       └─ AgentResult                 → 终态（text/usage）
  → 终态响应：{ok, text, usage}
```

协议事件是通知（无 id），客户端按当前请求 id 归组；终态响应有 id，且一轮恰好一个。
工具输出字段是 `tool_line.text`（不是 `line`）。

## 4. 会话与持久化

- 一个 session 一个 `strands.Agent`；Agent 自带消息历史。
- `SnapshotSessionManager(session_id, storage=LocalFileStorage(HISTORY_DIR), save_latest_on="message")`
  按消息落盘到 `backend/history/session/<sid>/`，构造 Agent 时自动恢复。
- 切换模型、Bot 配置、Skills/MCP 时：丢弃内存 Agent（并 `shutdown()` 收掉 MCP 子进程），
  下一轮按新配置重建；磁盘历史不丢。
- `agent/reset` 清服务端内存状态（Agent/Bot 配置），磁盘历史保留。

## 5. 协议方法

| 域 | 方法 |
|---|---|
| 握手 | `initialize` / `ping` / `config/get` |
| 会话 | `agent/chat` / `agent/cancel` / `agent/reset` |
| 模型 | `model/set` / `thinking/get` / `thinking/set` |
| Bot | `session/configure` |
| 主题 | `theme/list` / `theme/set` |

错误码：

- `-32700` 解析错误
- `-32600` 非法请求
- `-32601` 方法不存在
- `-32602` 参数非法
- `-32000` 模型调用失败
- `-32001` 已取消
- `-32003` 该会话上一轮还在跑

## 6. 工具、Skills、MCP

`harness.build_agent` 用 `create_harness` 装配：

```python
agent = create_harness(
    model=model,
    instructions=domain_instructions,
    builtin_tools={"web_search": "exa"},   # harness 默认 8 件套 + Exa 搜索
    builtin_plugins=[],                    # environment 注入关闭
    plugins=[Todos()],                     # todo_write
    skills=skill_objs or False,            # Bot 内联 AgentSkill
    mcp_servers=mcp_servers or None,       # Bot 的 stdio/HTTP MCP
    session=session_manager,
    memory=False,
    sandbox=WorkspaceSandbox(WORKSPACE),
    callback_handler=None,
)
```

工具清单：`shell`、`read`、`write`、`edit`、`web_fetch`、`web_search`、`programmatic_tool_caller`、
`subagent`、`todo_write`；有 Skills 时还有 `skills`。

边界：

- **文件**：`WorkspaceSandbox` 把 `read/write/edit/remove/list` 锁在 workspace，拒绝 `..` 与符号链接逃逸。
- **shell / 代码**：默认 `cwd=workspace`，但以当前用户权限运行，没有 OS 级隔离；命令可主动 `cd ..`。
- **MCP**：stdio 命令由用户配置，以同样权限启动；HTTP headers/env 在 localStorage 明文保存。
- **web_search**：走 Exa，搜索词会离开本机；`web_fetch` 通过 shell/curl 发起。
- 后端只监听 `127.0.0.1`；API key 只在后端进程内。

## 7. Bot 配置

`session/configure` 是三块配置的唯一入口：

```json
{
  "session": "sid",
  "instructions": "你是 Reviewer。",
  "skills": [
    {"name": "code-review", "description": "审代码", "instructions": "先看测试。"}
  ],
  "mcp_servers": {
    "fs": {"command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem", "D:/work"]}
  },
  "model": "fast/model",
  "effort": "high"
}
```

- `botconfig.py` 做纯域校验：名字/长度/上限/未知字段/stdio 与 HTTP 二选一。
- `runtime.RT.configs` 按 sid 保存 `BotConfig`；相同配置不重建，变化时丢弃 Agent。
- `instructions` 只追加在固定领域指令之后，不能覆盖工作区边界与语言规则。
- Skills 只接受内联内容（不读客户端路径）；MCP 用标准 `mcpServers` 形状。
- `model` / `effort` 是 Bot 覆盖值（空 = 全局）；`agent_for` 用 Bot 的模型建 Agent，
  `turn` 每轮按 Bot 的模型/档位写请求参数；委派时队友也用自己的 model/effort。
- `is_main=true` 时额外注入 `list_bots` / `delegate_to_bot` / `assign_tasks`，`bots` 是其他
  Bot 的档案；队友任务由 `runtime._run_delegated` 建一次性 Agent（`persist=False`），不递归
  带调度工具，结束后 shutdown。
- `todo_write` 的结构化 `todos` 不进通用工具卡：实时由 `tool_start.params` 写入
  `Turn.todos`；历史由 `snapshot.load_turns` 从函数调用参数恢复，前端用 `TodoCard` 渲染。

主 Bot 的委派不是同一线程里的多 Agent，而是「主 Bot 发起子任务 → 队友独立跑 → 结果返回」；
队友历史不写主会话快照，避免把两个上下文混在一起。

队友回复的接收链路：

```
delegate_to_bot(bot, task)              # 主 Agent 的工具调用
  → delegation.make_tools 的 runner
  → runtime._run_delegated(profile, task)
  → agent.invoke_async(task)            # 队友 Agent，persist=False
  → str(AgentResult)                    # 队友最终文本
  → 作为 toolResult 回给主 Agent
  → 主 Agent 继续生成最终回答
  → 前端 tool_start/tool_line/tool_end → 「Bot 回复」卡
```

目前队友的中间 thinking/tool 事件不会转发到主线程；主 Bot 只收到最终文本，避免上下文膨胀。
`assign_tasks` 用 `asyncio.gather` 并行跑多个队友，把各自结果拼成一段返回。

## 8. 配置

唯一读取 TOML 的是 `backend/config.py`：

- `$VERSE_HOME/config.toml`（默认 `~/.verse/config.toml`）：provider / 模型 / gateway。
- `<repo>/.verse/local.toml`：项目级覆盖，深合并。
- 唯一环境变量 `VERSE_HOME`；没有业务环境变量。
- 坏文件只警告并回退，不中断启动。
- `sanitize()` 是下发前唯一脱敏出口，明文 key 永不出后端。

主题由后端扫描 `<VERSE_HOME>/themes/*.json`，桌面端把当前选择存在 localStorage；
后端不代写用户配置。

## 9. 前端结构

- `App.vue`：布局装配，不直接发请求。
- `state.ts`：唯一状态与动作源；发送、重连、Bot 配置同步、会话持久化都在这里。
- `rpc.ts`：WebSocket 客户端，协议字段映射。
- `bots.ts`：Bot 档案、默认角色、Skills/MCP 类型与 localStorage 迁移。
- `components/`：`BotAvatar`、`BotDialog`、消息/工具/文件卡片；只读 props，不自己发请求。
- `styles.css`：米白/深色主题、Grok Bot 式胶囊输入、Bot 行、文件卡。

前端约定：

- `tool_line` 用 `text` 字段。
- 修改 `session.turns` 的最后一项要改响应式代理，不要改 `push` 前的 raw 对象。
- `configured` 缓存 key 是完整 Bot payload（instructions + skills + MCP），不是单看角色。
- 配置失败要 toast 并中止本轮，不能静默发送。

## 10. 测试

| 范围 | 命令 |
|---|---|
| 桌面类型 | `pnpm desktop:typecheck` |
| 桌面单测 | `pnpm desktop:test` |
| 后端静态 | `pnpm typecheck:backend` / `pnpm lint:backend` |
| 后端离线 | 见 README 的 pytest 列表 |
| 后端真模型 | `pnpm backend` + `pnpm test:backend` |

测试不往仓库写业务数据：pytest 用 `tmp_path`/`VERSE_HOME`；桌面测试用临时 localStorage。
`.artifacts/` 只放探针产物，已 gitignore。

## 11. 取舍

- **不做前端 agent 逻辑**：工具、上下文、提示词都在后端，两个前端（现在只剩桌面）只消费协议。
- **不默认关闭工具**：产品要“AI 队友”，默认给全套 harness 工具；安全靠工作区边界、localhost
  绑定和用户对 MCP/命令的信任，而不是靠隐藏 shell。
- **不引入 Electron/Tauri**：桌面壳用 MyGo，包体小、系统 webview 足够。
- **主题/ Bot 配置本地化**：桌面端 localStorage 保存用户选择；后端只提供主题目录与校验。
