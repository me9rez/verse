# AGENTS.md

给在这个仓库里干活的 AI 编码代理的工作约定。先读这一份，再读 `README.md`（用法）和
`docs/architecture.md`（协议与取舍），然后动手。

## 1. 这是什么

Verse 是一个 **Grok Bot 式桌面 AI 队友工作台**：MyGo（Go + 系统 webview）外壳 + Vue 3 页面，
共用一个 **Python agent 后端**（Strands Harness SDK）。

| 部分 | 位置 | 职责 |
|---|---|---|
| 桌面前端 | `desktop/`（Go + Vue 3） | MyGo 窗口/菜单/后端自启；Bot/线程/消息/工具卡/主题；JSON-RPC 客户端 |
| 唯一 agent 后端 | `backend/`（Python） | 协议、Strands harness、工具执行、会话历史、Bot 配置 |

三条铁律：

1. **所有 agent 能力只在 `backend/` 用 Strands Harness SDK 开发**；`desktop/src/` 不写工具执行、
   上下文拼接、提示词管理。
2. **`rpc`（`backend/rpc_server.py`）是唯一真实后端**，桌面端只消费协议；没有 mock 前端入口。
3. **改文件用编辑器/patch 工具**，不要用 shell 重定向或 PowerShell `Set-Content` / `WriteAllLines`
   重写文件（会改编码与换行符，git 会看到整文件重写）。

## 2. 环境与命令

- Node.js ≥ 22、pnpm；Go ≥ 1.27；Python ≥ 3.11 + uv。
- 根目录没有前端依赖，桌面端依赖在 `desktop/package.json`。

| 命令 | 作用 |
|---|---|
| `pnpm --dir desktop install` | 安装桌面端依赖（首次） |
| `pnpm desktop` | 构建前端 + `go run` 启动 MyGo 窗口（8765 没起时自动拉起 backend） |
| `pnpm desktop:web` | 只起 Vite（5180，配合 `MYGO_DEV_URL`） |
| `pnpm desktop:build` | 打包 `desktop/build/verse-desktop.exe` |
| `pnpm desktop:typecheck` | `vue-tsc --noEmit` |
| `pnpm desktop:test` | 桌面端 vitest（markdown/sessions/bots/format，离线） |
| `pnpm backend` | 单独起后端 `ws://127.0.0.1:8765` |
| `pnpm test:backend` | 后端 pytest 全量（含真模型用例，需要可用 provider） |
| `pnpm typecheck:backend` | pyright（0 错是硬门禁） |
| `pnpm lint:backend` | ruff（0 错是硬门禁） |

验收口径：**`pnpm desktop:typecheck` 0 错 + 受影响套件全绿**；后端改动再加 pyright/ruff。
只碰文档时例外。真模型用例撞上游限流时等一分钟单跑，不要改断言。

## 3. 架构与依赖方向

```
desktop/src/App.vue
  → state.ts → rpc.ts → backend/rpc_protocol.py
  → components/*（只渲染，不直接发请求）
```

后端内部单向无环：

```
rpc_server → server → dispatch → methods_* → {turn, runtime} → harness
  → {bootstrap, config, projection, sandbox, botconfig}
```

`rpc_protocol`（信封/错误码/`Conn`）只被只读引用。纯域模块（`rpc_protocol`、`images`、
`thinking`、`modes`、`botconfig`、`projection`、`sandbox`、`harness`）**导入期不得有副作用**
（不 chdir、不建目录、不打网络）；`bootstrap.init()` 是唯一允许 chdir 的地方，由
`backend/tests/test_unit_purity.py` 守着。

### 会话

一个 session 一个 `strands.Agent`。历史用
`SnapshotSessionManager(session_id, storage=LocalFileStorage(HISTORY_DIR), save_latest_on="message")`
落盘到 `backend/history/session/<sid>/`，构造 Agent 时自动恢复；切换模型/配置时丢 Agent 即可，
磁盘历史不动。

### Bot 配置

桌面端每个 Bot 的配置经 `session/configure` 下发：

- `instructions`：Bot 角色，只追加在固定领域指令之后（不覆盖工作区边界/语言规则），≤4000 字。
- `skills`：内联 Agent Skill（name 必须 kebab-case，description ≤800，instructions ≤20000，最多 20）。
- `mcp_servers`：标准 mcpServers（stdio `command/args/env/cwd` 或 HTTP `url/headers`，最多 20）。
- `model` / `effort`：该 Bot 的模型与思考档位覆盖，空 = 跟随全局 `model/set` / `thinking/set`；
  队友档案也带这两个字段，委派时按队友自己的模型/档位建 Agent。

`botconfig.py` 做纯域校验；`runtime.RT.configs` 是唯一写点。配置变化时 shutdown 旧 Agent
（MCP 子进程一起收掉），下一轮按新配置重建。

`is_main=true` 的 Bot 额外拿到 `list_bots` / `delegate_to_bot` / `assign_tasks` 三个工具；
`bots` 是「其他 Bot」的档案（名字 + 角色 + Skills + MCP），由桌面端随 `session/configure`
下发。队友任务走 `runtime._run_delegated`：独立 Agent、`persist=False`、不递归带调度工具，
结束后 shutdown，不写主会话快照。

### 工具

`harness.build_agent` 开放 harness 全套工具：`shell`、`read`、`write`、`edit`、`web_fetch`、
`web_search`（Exa）、`programmatic_tool_caller`、`subagent`，外加 SDK `Todos()` 的 `todo_write`。

- 文件工具由 `WorkspaceSandbox` 锁在 workspace；拒绝越界与符号链接逃逸。
- `shell`/代码执行默认 `cwd=workspace`，但以当前用户权限运行，**没有 OS 级隔离**。
- MCP 命令同样以当前用户权限启动；env/headers 在 localStorage 明文保存。

## 4. 落点速查

| 想改什么 | 改哪里 | 不要碰 |
|---|---|---|
| 桌面 UI / 交互 | `desktop/src/App.vue` + `components/` + `styles.css` | 不在组件里直接发 RPC，统一走 `state.ts` |
| Bot 档案 / Skills / MCP 编辑 | `desktop/src/bots.ts`、`BotDialog.vue`、`state.ts` 的 `botPayload()` | 配置只走 `session/configure` |
| 新 RPC 方法 / 事件 | `backend/rpc_protocol.py`（SSOT）+ `methods_*.py` + `dispatch.py` | 已有字段语义与「一轮一个终态」 |
| 模型 / provider | `backend/config.py` + `~/.verse/config.toml` 的 `[providers.*]`/`[models.*]` | 不把 key 下发前端 |
| 新工具 / agent 能力 | `backend/harness.py` 的 `build_agent(...)` | 不在前端实现工具 |
| 新配置项 | `backend/config.py` 的 `DEFAULTS` + `docs/config.example.toml` + README | `config/get` 必须脱敏 |
| 主题 token | `backend/theme.py` 的 `DARK`/`LIGHT`/`TOKENS` + 桌面端 palette | token 名与 Kimi 对齐，不改名 |

## 5. 前端约定

- **协议字段别写错**：工具输出事件是 `tool_line` 的 `text`，不是 `line`。
- **响应式要改数组元素本身**：`session.turns.push(raw)` 后直接改 `raw` 不会触发 Vue 渲染；
  必须改 `session.turns[len - 1]` 的响应式代理。
- **Bot 配置变更要清缓存**：`configured` map 的 key 是完整 payload（instructions + skills + MCP），
  不能只比 instructions；Bot 编辑后清掉相关会话的 key，下一轮重新下发。
- **错误要可见**：`session/configure` 失败时 toast 并中止本轮，不能静默降级发送。
- 不要在 UI 文案里暴露内部实现细节；面向用户只说产品行为。

## 6. 后端约定

- 协议字段只加不改；旧客户端行为保持兼容。
- `config/get` 永不下发明文 key；`sanitize()` 是唯一出口。
- 端口只允许 `127.0.0.1`。
- 测试不往仓库写数据：pytest 用 `tmp_path` / `VERSE_HOME` 临时目录；桌面测试用临时 localStorage。
- 大改动先写方案到 `.hermes/plans/YYYY-MM-DD_HHMMSS-slug.md`。
- **不要自作主张 commit / push / 重写历史**；用户明确说提交时才做。
- 提交信息用中文 conventional commits：`feat(desktop)` / `fix(backend)` / `docs` / `refactor` /
  `test` / `chore`。

## 7. Windows 注意

- Bash 工具走 PowerShell 7；丢弃输出用 `| Out-Null`，不要 `>nul`（会创建文件）。
- 改文件用编辑器/patch 工具，避免编码与换行被 shell 重写。
- 桌面壳关闭时要回收后端：Windows 用 `taskkill /T`；开发时用 `MYGO_DEV_URL` 指 Vite。
- 剪贴板读图走 PowerShell `Get-Clipboard -Format Image`（如果以后加桌面贴图能力）。

## 8. 文档

- `README.md`：安装、启动、配置、架构速览。
- `docs/architecture.md`：协议、数据流、工具、会话与前端结构。
- `docs/grok-bot.md`：Grok Bot 调研与能力差距。
- `desktop/README.md`：MyGo 外壳、开发模式、Bot Skills/MCP 配置。

文档改动与代码同批提交；不要让 README 再出现 TUI 命令或 `src/` 路径。
