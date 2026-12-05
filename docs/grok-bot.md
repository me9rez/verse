# 对齐 Grok Bot：调研与落地记录

> 调研时间：2026-12-05。对象是 X Corp 的 **Grok Bot**（App Store id `6794501026`，v1.30.0，
> 2026-12-04 更新；listing 里 © 2026 Anysphere, Inc.），辅助参考同门的 Grok 聊天 App（id `6670324846`）。

## 1. 它是什么

Grok Bot 不是「一个聊天框」，而是 **一支常驻的 AI 队友**：

- **Bot 是同事**：每个 Bot 有名字、头像、职责；可以同时养多个（Chief of staff、Inbox Manager、
  Sales Outbound、Bug Triager…），各自盯一条工作流。
- **线程 = 任务**：侧栏是任务列表，不是单纯的聊天历史；每行有 Bot 图标、任务标题、
  最近状态（"Outreach drafts queued for…"）和时间。
- **长活 + 审批**：Bot 可以登录你的工具、跨网站干活，遇到需要拍板的地方回来找你
  （邮件草稿的 Send、行程的 Approve、日历的 A/B/C 选项）。
- **Routines**：把每天重复的流程交给它（"Every weekday at 8am, check inbox…"），
  它按计划反复跑。
- **多 Bot 协作**：一个线程里可以放几个 Bot，互相交接；也可以并行跑不同任务。
- **移动 + 桌面连续**：iPhone 上发任务，桌面接着看同一个线程。

这些能力来自 App Store 描述（AI teammates / signs in to your tools / multiple Bots /
routines / approvals / connectors），截图则展示了它们在界面里的具体形态。

## 2. 界面语言（从官方截图拆出来的）

### 布局

- 左侧栏（约 220–270px）：顶部 `搜索 / + / …`；下面一排 **横向 Bot 头像**（彩色小怪物 + 名字）；
  再下面是 **任务线程列表**（彩色图标 + 标题 + 一行状态 + 时间）；底部是当前账号。
- 主区：顶栏 = Bot 头像 + 名字（+ 设备/窗口图标、`…`）；中间是对话流；底部是悬浮的胶囊输入框。
- 移动端没有侧栏：顶部返回 + Bot 头像 + 名字 + `…`。

### 视觉

- **米白底**（约 `#F6F3EC` / `#FBFAF7`），黑字；用户消息是 **纯黑胶囊**、白字；
  Bot 消息是 **无气泡正文**（或极浅的灰卡片）。
- **彩色小怪物头像**：紫/蓝/绿/橙/粉/棕等纯色，形状有 blob、云、水滴、星星、花、六边形；
  每只都有两只白色斜眼。这是最强的品牌记号。
- **富卡片**：连接器（Google Calendar · Connected · Manage）、选项 A/B/C、邮件草稿
  （From/To/正文 + Manage Rules/Save Draft/Send）、链接预览（图片 + 域名）、文件卡
  （Summary.docx · 6 KB）。
- **状态**：`Pulled and added`、`Sent`、`Done`、`Approved` 这类短 chip；用户常用黑色短句回复。
- **输入框**：白色胶囊，左侧 `+`，占位是 `Ask <Bot 名字>`，右侧麦克风；整体悬浮在底部。
- 字体：几何无衬线（Inter/Söhne 一类），标题偏大、字重 600 左右。

### 交互

- 先给结论 / 待办，再给细节；需要你决定时把选项做成可点的卡片。
- 审批是**对话的一部分**：Bot 给出草稿/方案，用户回 "Send it" / "Approve"。
- Bot 会持续汇报进度（"Morning run complete. 6 drafts ready, 1 urgent."）。

## 3. 我们落地了什么（desktop/）

### 视觉

- 默认改为 **米白 + 黑** 的 Grok Bot 配色；深色主题保留。
- 侧栏改为：品牌 / 搜索 / 新建 → **Bot 头像横排**（可横向滚动）→ 任务线程列表
  （Bot 头像 + 标题 + 状态副标题 + 时间）→ 底部「本地工作区 / Bots 在线」。
- 顶栏改为：Bot 头像 + 名字 + 职责；右侧连接器入口、`…`。
- 用户消息改成黑色胶囊；Bot 消息改成无气泡正文；工具/文件改成浅色富卡片。
- 空态：大号 Bot 头像 + 名字 + 职责 + Workspace 连接器卡 + 四个任务建议。
- 输入框：胶囊 + `+` + `Ask <Bot>` + 发送。

### 功能

- **Bots**：内置 Chief of staff / Builder / Code Scout / Reviewer；可新建、改名、改职责、
  换颜色/形状、删除（线程自动转给第一个 Bot）。
- **每个 Bot 的职责真的生效**：新增后端 `session/configure`，把 Bot 角色追加进该会话的
  system prompt（不覆盖工作区边界/语言规则）；改角色会重建该会话的 Agent，历史快照不丢。
- **任务线程**：会话绑定 Bot，侧栏显示标题/状态/时间；支持搜索线程与 Bot。
- **执行策略**：不设 Plan/Execute 切换；Bot 直接执行，需要拍板时在对话里提问，
  不再有「批准并执行」按钮。
- **富卡片**：`read/write/edit` 的工具结果渲染成文件卡（文件名、写入行数/路径、状态、可展开输出）；
  其他工具渲染成紧凑工具卡。
- **连接器**：Workspace 卡片显示当前工作区，Manage 打开设置；设置里展示后端/模型/工作区。
- **Bot 级 Skills / MCP**：每个 Bot 可单独配内联 Skills（name/description/instructions）和
  MCP servers（stdio command/args/env/cwd 或 HTTP url/headers）；经 `session/configure` 下发，
  配置变化时 shutdown 旧 Agent、下一轮重建。MCP 工具自动带 `<server>_` 前缀，`skills` 工具负责
  渐进加载。这样每个 Bot 的能力边界是独立的，不是全局开关。

## 4. 还没对齐的（按缺口大小）

| Grok Bot 能力 | 现状 | 要补什么 |
|---|---|---|
| 多 Bot 同一线程协作 | **主 Bot 调度已支持**：`list_bots` / `delegate_to_bot` / `assign_tasks`，队友独立跑子任务 | 仍缺「同一线程内多 Bot 交接」；前端模型仍是 `Session` 单 Bot，队友不共享主会话快照 |
| Routines（每天 8 点跑） | 无 | 需要真正的调度器与后台执行（`background_tasks` 目前是关的），不能只做 UI |
| 常驻 / 关掉电脑也继续跑 | 无 | 需要后台任务队列、持久化运行状态、通知；当前 RPC 是「一轮一连接」 |
| Bot 级 Skills / MCP | **已支持**：内联 Skills + stdio/HTTP MCP，按 Bot 隔离 | 继续补：MCP 工具审批、连接器健康检查、密钥托管 |
| 登录第三方工具（Gmail/CRM/日历） | 只有本地 Workspace | 需要 OAuth/凭据托管、浏览器自动化与安全边界；不能用假连接器 |
| 语音输入 / 语音对话 | 无 | 需要录音、转写（Whisper 或端点 STT）与语音合成 |
| 邮件草稿 / 链接预览 / A-B-C 选项卡 | 文件卡、工具卡有；其余无 | 需要对应工具/数据源，以及消息富块协议（后端事件里带结构化 payload） |
| 移动端 / 桌面连续 | 仅桌面 | 需要账号体系与云端同步；本地版可以先做导出/导入 |
| 账号 / 团队 / 计费 | 无 | 本地单机版不需要，真要产品化再补 |

## 5. 设计 token（desktop 实现）

| 角色 | 浅色 | 深色 |
|---|---|---|
| 背景 | `#F6F3EC` | `#0E0E0F` |
| 侧栏 | `#FBF9F4` | `#121213` |
| 卡片 | `#FFFFFF` | `#18181A` |
| 主文字 | `#16140F` | `#ECECEC` |
| 次文字 | `#5F5A50` | `#A3A3AC` |
| 用户气泡 | `#111111` / 白字 | `#F1F1EF` / 黑字 |
| 分割线 | `rgba(22,20,15,.09)` | `rgba(255,255,255,.09)` |
| Bot 色板 | `#8B5CF6 #3B82F6 #10B981 #F59E0B #EF4444 #EC4899 #14B8A6 #A16207` |

## 6. 参考

- Grok Bot App Store：[apps.apple.com/us/app/grok-bot/id6794501026](https://apps.apple.com/us/app/grok-bot/id6794501026)
  （v1.30.0，2026-12-04；6 张 iPhone 截图 + 4 张 iPad 截图）
- Grok App Store：[apps.apple.com/us/app/grok/id6670324846](https://apps.apple.com/us/app/grok/id6670324846)
  （v1.4.72，2026-12-03；Imagine / Voice / 实时 X 信息）
- 截图原图存于本次调研的本地 `.artifacts/`（已清理），关键形态已在上文文字化。
