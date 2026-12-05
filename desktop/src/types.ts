/** 桌面端的数据模型：会话 / 轮次 / 工具 / 主题 / 配置视图（与后端协议一一对应）。 */

export type RawImage = { media_type: string; data: string }

export type ToolStatus = 'running' | 'ok' | 'error'

export type ToolCall = {
  id: string
  name: string
  /** 单行摘要（服务端已拼好：`write /path`） */
  arg: string
  params?: Record<string, unknown>
  output: string
  status: ToolStatus
}

export type ThinkingBlock = { text: string; done: boolean }

export type TurnRole = 'user' | 'assistant' | 'system'

export type Turn = {
  id: string
  role: TurnRole
  text: string
  images?: RawImage[]
  thinking: ThinkingBlock[]
  tools: ToolCall[]
  error?: string
  at: number
  /** 正在流式输出（仅 assistant） */
  streaming?: boolean
}

export type Session = {
  id: string
  /** 服务端 session id：同一 sid 才能在重启后接回磁盘历史 */
  serverSid: string
  /** 绑定的 Bot（bots.ts），决定裁剪后的 system prompt 与头像 */
  botId: string
  title: string
  createdAt: number
  updatedAt: number
  turns: Turn[]
}

export type Usage = Record<string, number>

export type ModelEntry = {
  alias: string
  provider: string
  model: string
  max_context_size: number
  max_input_size: number
  max_output_size: number
  capabilities: string[]
  support_efforts: string[]
  default_effort: string
  off_effort: string
  base_url: string
  display_name: string
  reasoning_key: string
  adaptive_thinking: boolean | null
}

export type ConfigView = {
  default_model: string
  gateway: { host: string; port: number; workspace: string; history: string; log_level: string }
  providers: Array<{ name: string; type: string; base_url: string; api_key: string }>
  models: ModelEntry[]
}

export type BootPayload = { config: ConfigView; sources: string[] }

export type ThinkingInfo = {
  effort: string
  model: string
  support_efforts: string[]
  default_effort: string
  off_effort: string
  capabilities: string[]
}

export type ThemeOption = {
  name: string
  displayName: string
  base: 'dark' | 'light'
  colors: Record<string, string>
  source: 'builtin' | 'custom'
  path?: string
}

export type ThemeCatalog = {
  current: string
  requested: string
  base: 'dark' | 'light'
  colors: Record<string, string>
  themes: ThemeOption[]
}

export type ConnectionState = 'connecting' | 'online' | 'offline' | 'reconnecting'

export type ChatHandlers = {
  answerDelta: (text: string) => void
  thinkingDelta: (text: string) => void
  thinkingEnd: () => void
  toolStart: (tool: ToolCall) => void
  toolLine: (id: string, line: string) => void
  toolEnd: (id: string, status: ToolStatus) => void
}
