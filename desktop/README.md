# Verse Desktop

用 [MyGo](https://mygo.run/zh)（Go + 系统 webview）做桌面外壳，前端是 Vue 3 的
**Grok Bot 式 AI 队友工作台**：彩色 Bot 头像、任务线程侧栏、黑色用户气泡、文件/工具富卡片、
Plan 模式「批准并执行」、米白/深色主题。agent 能力仍然全部在仓库根目录的 `backend/`
（Strands Harness SDK），桌面端只负责渲染和协议客户端。

> Grok Bot 的调研/差距表见 [`../docs/grok-bot.md`](../docs/grok-bot.md)。
> 每个 Bot 的职责会经 `session/configure` 追加进该线程的 system prompt，不是纯 UI 换皮；
> Bot 还可以单独配置 Skills（内联能力包）和 MCP servers（stdio/HTTP），配置变化后下一轮重建 Agent。

## 结构

```
desktop/
├── main.go            MyGo 应用：窗口、菜单、自动拉起/回收 backend 子进程
├── proc_*.go          Windows 隐藏控制台 / 结束进程树
├── index.html         Vite 入口
├── src/
│   ├── App.vue        布局（侧栏 + 顶栏 + 对话流 + 输入框）
│   ├── state.ts       会话/模型/模式/主题状态 + RPC 动作
│   ├── bots.ts        Bot 档案（名字/职责/颜色/形状）+ 默认四只 + 持久化
│   ├── rpc.ts         WebSocket JSON-RPC 客户端（协议见 backend/rpc_protocol.py）
│   ├── markdown.ts    安全的最小 Markdown 渲染
│   ├── sessions.ts    localStorage 持久化（含配额回退：丢图保文字）
│   └── components/    Sidebar / TopBar / Thread / TurnView / Composer / BotAvatar / BotDialog / SettingsDialog
├── test/              vitest（markdown / sessions / format，纯离线）
└── dist/              vite 产物（gitignore；编译时 go:embed 进 App）
```

## 环境

- Go **1.27+**
- Node **22+** + pnpm
- Windows 10/11 需要 WebView2 Runtime（Windows 11 自带；macOS/Linux 用系统 WebKit）
- 后端依赖见 `../backend/pyproject.toml`（`uv sync`）

## 跑起来

### 一键（构建前端 + 起桌面 App）

```bash
pnpm --dir desktop install      # 首次
pnpm desktop                    # 等价于 pnpm --dir desktop app
```

App 启动时会检查 `127.0.0.1:8765`：没在跑就尝试从 `../backend` 拉起
`uv run python rpc_server.py`（找不到 `uv` 则用 `backend/.venv` 里的 python）。
后端日志写到 MyGo 的缓存目录下 `verse-desktop-backend.log`（菜单「帮助 → 打开后端日志」）。

### 开发（热更新）

```bash
# 终端 1（仓库根）：起后端
pnpm backend

# 终端 2：Vite（http://localhost:5180）
pnpm desktop:web

# 终端 3（desktop/）：让窗口加载开发服务器
# PowerShell:
$env:MYGO_DEV_URL="http://localhost:5180"; go run .
# bash:
MYGO_DEV_URL=http://localhost:5180 go run .
```

编辑 `src/` 或 `style` 文件会立即热更新；改 `main.go` 需要重新 `go run .`。

### 打包可执行文件

```bash
pnpm desktop:build      # → desktop/build/verse-desktop.exe
```

`dist/` 为空（干净克隆）时 `go build` 也能过，App 会显示「前端还没有构建」的提示页。
要把 Python 后端一起分发给最终用户，还需要额外打包 Python/uv（当前 App 默认从仓库同级
`backend/` 找后端，或用 `VERSE_BACKEND_DIR` 指定目录）。

## Bot 的 Skills / MCP

- **主 Bot**：Bot 编辑弹窗里勾「设为主 Bot」，它就能 `list_bots` / `delegate_to_bot` /
  `assign_tasks` 调度其他 Bot；其他 Bot 的档案（角色、模型、思考档位、Skills、MCP）会一起下发给后端。
- **模型 / 思考档位**：Bot 编辑弹窗里可单独选模型和思考等级；空值跟随设置页全局。
- **Skills**：在 Bot 编辑弹窗里填 `name`（kebab-case）、描述、Instructions（markdown）。
  后端转成内联 `AgentSkill`，模型先看元数据，需要时用 `skills` 工具加载完整内容。
- **MCP**：stdio（`command` + 参数 + env + cwd）或 HTTP（`url` + headers）。后端交给
  `create_harness(mcp_servers=...)` 连接，工具名默认 `<server>_<tool>`。
- 配置随 Bot 存在 localStorage；每轮发送前如果配置变了，先 `session/configure` 再 chat，
  旧 Agent 会被 shutdown（MCP 子进程一起收掉），下一轮按新配置重建。
- **安全**：MCP 命令以当前用户权限执行，env/headers 在 localStorage 里是明文；
  只连接你信任的 server，别把长期 token 配进不认识的命令。

## 验证

```bash
pnpm desktop:typecheck   # vue-tsc
pnpm desktop:test        # vitest：markdown / sessions / bots / format
cd desktop && go vet ./... && go build ./...
```

## 项目定位

`desktop/` 是项目现在唯一的前端；根目录的终端 TUI 已删除。桌面端只通过
`backend/rpc_server.py` 的 WebSocket JSON-RPC 协议工作，不包含任何 agent 逻辑；
事件、usage、model/mode/effort/theme 方法与后端 `rpc_protocol.py` 保持一致。
