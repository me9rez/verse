# Verse · 桌面 AI 队友工作台

Verse 是一个 **Grok Bot 式**的桌面 AI 队友工作台：多个常驻 Bot、按任务组织的线程、
文件/工具富卡片，以及每个 Bot 独立的 Skills 与 MCP 连接。界面是 Vue 3，外壳是
[MyGo](https://mygo.run/zh)（Go + 系统 webview），agent 能力全部在 Python 后端，基于
**Strands Harness SDK**。

> 项目现在只保留桌面端（`desktop/`）和唯一后端（`backend/`）。TUI 模式已删除。

## 功能

- **Bot = 一个常驻队友**：Chief of staff / Builder / Code Scout / Reviewer 四个默认角色，
  可新建、改职责、换颜色/形状；切换 Bot 就是切换它的任务线程。
- **线程 = 一个任务**：侧栏显示 Bot 头像、标题、状态和时间；支持搜索、置顶/删除、恢复历史。
- **直接执行**：没有 Plan / Execute 切换；Bot 直接动手，需要澄清时在对话里问，不再有「批准并执行」按钮。
- **完整工具链**：`shell`、`read`、`write`、`edit`、`web_fetch`、`web_search`（Exa）、
  `programmatic_tool_caller`、`subagent`，以及 `todo_write`；配了 Skills 还会有 `skills` 工具。
- **主 Bot 调度**：主 Bot 可以列出其他 Bot，把单个任务委派给某个队友，或并行分配多个任务；
  队友按自己的角色、Skills 和 MCP 独立执行。流程是「`delegate_to_bot` 工具调用 → 队友一次性
  Agent 返回最终文本 → 文本作为工具结果回到主 Bot」，主 Bot 再总结给用户；桌面上会显示成
  「Bot 回复」工具卡，展开即可看到原文。
- **Todo 清单**：`todo_write` 会渲染成会话内的可折叠任务卡，显示完成进度、
  当前进行项和每项状态；重开应用后从快照恢复。
- **Bot 级模型 / 思考**：每个 Bot 可单独选择模型和思考等级（空 = 跟随设置页全局）；
  委派给队友时也按队友自己的模型/档位执行。
- **Bot 级 Skills**：每个 Bot 可配内联能力包（name / description / instructions），模型按需加载。
- **Bot 级 MCP**：stdio（command/args/env/cwd）或 HTTP（url/headers），工具名自动带 `<server>_` 前缀。
- **富卡片**：`read/write/edit` 渲染成文件卡（路径、行数、状态、可展开输出）；工具调用有独立状态。
- **桌面体验**：米白 / 深色主题、拖图/贴图、斜杠命令、本地会话与 Bot 配置持久化、自动拉起后端。
- **协议单一**：桌面端只消费 WebSocket JSON-RPC；agent、工具、上下文、会话历史都在后端。

## 截图 / 设计参考

Grok Bot 的界面拆解、能力差距和设计 token 见 [`docs/grok-bot.md`](docs/grok-bot.md)。

## 快速开始

要求：

- **Node.js ≥ 22**（桌面端 Vite / Vue）
- **Go ≥ 1.27**（MyGo 桌面外壳）
- **Python ≥ 3.11** + [uv](https://docs.astral.sh/uv/)（后端）
- **pnpm**

```bash
# 1. 桌面端依赖（根目录本身没有前端依赖）
pnpm --dir desktop install

# 2. 配置模型（可选；不配也能打开界面，只是不能真正聊天）
mkdir -p ~/.verse
cp docs/config.example.toml ~/.verse/config.toml
# 编辑 [providers.*] / [models.*]，填入 base_url 与 api_key

# 3. 构建前端 + 启动 MyGo 窗口（自动拉起 backend，监听 8765）
pnpm desktop
```

首次启动如果 8765 已被占用，App 会直接复用已有后端。窗口关闭时会回收它启动的后端进程。

## 常用命令

| 命令 | 作用 |
|---|---|
| `pnpm desktop` | 构建桌面前端 + 启动 MyGo 窗口；自动拉起后端 |
| `pnpm desktop:web` | 只启动 Vite（http://localhost:5180），配合 `MYGO_DEV_URL` 热更新 |
| `pnpm desktop:build` | 打包 `desktop/build/verse-desktop.exe` |
| `pnpm desktop:typecheck` / `pnpm typecheck` | Vue / TypeScript 类型检查 |
| `pnpm desktop:test` / `pnpm test` | 桌面端 vitest（markdown / sessions / bots / format） |
| `pnpm backend` | 单独启动后端：`ws://127.0.0.1:8765` |
| `pnpm test:backend` | 后端 pytest 全量（含真模型用例，需要可用 provider） |
| `pnpm typecheck:backend` | pyright 检查 `backend/` |
| `pnpm lint:backend` | ruff 检查 `backend/` |

离线验收通常跑：

```bash
pnpm desktop:typecheck
pnpm desktop:test
cd backend && ./.venv/Scripts/python.exe -m pytest tests/test_config.py tests/test_projection.py \
  tests/test_unit_harness.py tests/test_unit_images.py tests/test_unit_modes.py \
  tests/test_unit_protocol.py tests/test_unit_purity.py tests/test_unit_sandbox.py \
  tests/test_unit_thinking.py tests/test_unit_turn_events.py tests/test_unit_session_configure.py \
  tests/test_unit_botconfig.py -q
```

Windows 下把 `./.venv/Scripts/python.exe` 换成 `backend/.venv/Scripts/python.exe`；Linux/macOS 用
`backend/.venv/bin/python`。

## 配置

唯一读取配置的是后端 `backend/config.py`。文件按「内置默认 ← 用户配置 ← 项目覆盖」深合并：

| 文件 | 内容 |
|---|---|
| `~/.verse/config.toml` | provider / 模型 / gateway（复制 `docs/config.example.toml`） |
| `<repo>/.verse/local.toml` | 项目级覆盖，schema 相同，已 gitignore |

- 唯一环境变量是 `VERSE_HOME`：整体切换配置目录（测试隔离也用它）。
- `providers.<name>.api_key` 明文存在本地文件；`config/get` 只下发 `***set***` 或空串，
  明文 key 永远不会到前端。
- 坏 TOML 只警告并回退，不中断启动。
- 主题选择、Bot 档案、Skills/MCP 配置由桌面端保存在 localStorage；后端不代写用户配置。

`config.toml` 最小示例：

```toml
default_model = "my/model"

[providers.my]
type = "openai"
base_url = "https://api.example.com/v1"
api_key = "sk-..."

[models."my/model"]
provider = "my"
model = "your-model-id"
max_context_size = 200000
```

完整字段（上下文预算、思考档位、`overrides`、多模态能力等）见
[`docs/config.example.toml`](docs/config.example.toml)。

## 架构

```
desktop/                         MyGo 外壳 + Vue 3 前端
  main.go                        窗口/菜单/后端自启/退出回收
  src/
    App.vue                      布局与主要交互
    state.ts                     应用状态、Bot/线程、发送与配置同步
    rpc.ts                       WebSocket JSON-RPC 客户端
    bots.ts                      Bot 档案与 Skills/MCP 类型
    components/                  BotAvatar / BotDialog / 消息与工具卡片
    styles.css                   Grok Bot 风格的主题与布局

backend/                         Python agent 后端（唯一真实实现）
  rpc_server.py                  入口，监听 127.0.0.1:8765
  rpc_protocol.py                协议 SSOT（JSON-RPC 2.0 over WebSocket）
  dispatch.py / methods_*.py     方法分发与实现
  runtime.py                     每会话 Agent / 模式 / BotConfig
  harness.py                     Strands Harness SDK 装配（模型、工具、Skills、MCP）
  botconfig.py                   Bot 级输入校验（纯域）
  sandbox.py                     WorkspaceSandbox：文件边界 + 命令 cwd
  turn.py                        Strands 事件 → 协议事件
  history/session/<sid>/         会话快照（gitignore）

docs/
  architecture.md               协议、数据流、目录与取舍
  grok-bot.md                   Grok Bot 调研与能力差距
  config.example.toml           配置字段说明
```

数据流：

1. 桌面端通过 `initialize` / `config/get` 握手，拿到脱敏配置、模型和主题目录。
2. 用户发送消息前，如果 Bot 配置变化，先调 `session/configure`（角色 + Skills + MCP）。
3. `agent/chat` 触发后端为该 session 构造/复用 `strands.Agent`，流式事件通过 `agent/event` 通知。
4. 工具调用、思考、正文增量都进入同一份转写；终态响应带全文与 usage。
5. 会话快照由 `SnapshotSessionManager` 落盘，重启后按 session 恢复。

协议字段、错误码和事件形状以 [`backend/rpc_protocol.py`](backend/rpc_protocol.py) 的模块
docstring 为准；更完整的设计说明见 [`docs/architecture.md`](docs/architecture.md)。

## 工具与安全边界

Bot 默认拥有 harness 全套工具，这意味着它真的能执行命令、读写文件、访问网络和派生子 agent：

- `read` / `write` / `edit` / 文件操作：锁在配置的 workspace 内，拒绝 `..` 与符号链接逃逸。
- `shell` / 代码执行：默认 `cwd=workspace`，但**以当前用户权限运行，没有操作系统级隔离**；
  命令里主动 `cd ..` 无法被应用层阻止。
- `web_search` 走 Exa，搜索词会发送到 `exa.ai`；`web_fetch` 由 shell/curl 发起。
- MCP server 由用户配置的命令启动，拥有同样的用户权限；env/headers 以明文存在 localStorage。
- 后端只监听 `127.0.0.1`，不对外暴露；API key 只存在后端进程内。

只连接你信任的 MCP server，不要把长期 token 配进不认识的命令。

## 开发

```bash
pnpm --dir desktop install
pnpm desktop:web        # 前端热更新；另开终端 pnpm backend
pnpm backend            # 后端
pnpm desktop:typecheck
pnpm desktop:test
```

桌面壳：

```bash
cd desktop
pnpm build
go run .
```

打包：

```bash
pnpm desktop:build
# → desktop/build/verse-desktop.exe
```

`desktop/dist/` 为空时也能 `go build`，App 会显示「前端还没有构建」的提示页。要把 Python
后端一起分发给最终用户，还需要额外打包 Python/uv（当前 App 默认从仓库同级 `backend/` 找后端，
或通过 `VERSE_BACKEND_DIR` 指定目录）。

## 文档

- [`docs/architecture.md`](docs/architecture.md) — 后端协议、会话、工具与前端结构
- [`docs/grok-bot.md`](docs/grok-bot.md) — Grok Bot 调研、截图拆解、能力差距
- [`desktop/README.md`](desktop/README.md) — 桌面壳、开发模式、Bot 的 Skills/MCP 配置
- [`AGENTS.md`](AGENTS.md) — 仓库工作约定与改动落点

## License

MIT
