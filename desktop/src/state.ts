/**
 * 桌面端的应用状态与动作（Vue reactive 单例）。
 *
 * 聊天流是「一条用户消息 + 一条 assistant 消息」：RPC 的增量事件直接落到
 * assistant.turns 里，视图只读 store，不自己拼协议。
 */
import { computed, reactive } from 'vue'
import {
  createBot as makeBot,
  defaultBots,
  loadBots,
  saveBots,
  sanitizeMcpName,
  slugSkillName,
  type Bot,
  type BotMcp,
  type BotShape,
  type BotSkill,
} from './bots'
import { RpcClient, RpcError } from './rpc'
import {
  createSession,
  deleteSession,
  loadSessions,
  newId,
  saveSessions,
  sortSessions,
  titleFromTurns,
} from './sessions'
import type {
  ConfigView,
  RawImage,
  Session,
  ThemeCatalog,
  ThinkingInfo,
  Turn,
  Usage,
} from './types'

const RPC_URL = (import.meta.env.VITE_RPC_URL as string | undefined) ?? 'ws://127.0.0.1:8765'
const MODEL_KEY = 'verse.desktop.model.v1'
const THEME_KEY = 'verse.desktop.theme.v1'
const RETRY_MS = 4000

export const VERSION = '0.1.0'

const saved = loadSessions(window.localStorage)

export const store = reactive({
  sessions: saved.sessions as Session[],
  currentId: saved.currentId ?? '',
  bots: loadBots(window.localStorage) as Bot[],
  config: null as ConfigView | null,
  model: '',
  provider: '',
  effort: '',
  thinking: null as ThinkingInfo | null,
  theme: null as ThemeCatalog | null,
  usage: null as Usage | null,
  connection: 'connecting' as 'connecting' | 'online' | 'offline',
  bootError: '',
  streaming: false,
  settingsOpen: false,
  botDialogOpen: false,
  editingBotId: '' as string,
  sidebarOpen: true,
  search: '',
  toast: '',
})

// 默认 Bot 也要落盘一次：否则「删除/改名」在下次启动时会被默认列表覆盖
saveBots(store.bots, window.localStorage)

const client = new RpcClient(RPC_URL)
let connecting = false
let retryTimer: number | undefined
let toastTimer: number | undefined
let saveTimer: number | undefined
/** sid → 已下发的 Bot 指令文本：只在 Bot 变更时重发，避免每轮重建 Agent */
const configured = new Map<string, string>()

export const currentSession = computed<Session | undefined>(() =>
  store.sessions.find((s) => s.id === store.currentId),
)

export function botFor(session: Session | undefined): Bot | undefined {
  if (!session) return store.bots[0]
  return store.bots.find((b) => b.id === session.botId) ?? store.bots[0]
}

export const currentBot = computed<Bot>(() => botFor(currentSession.value) ?? defaultBots()[0]!)

export const currentThreads = computed(() => sortSessions(store.sessions))

export const models = computed(() => store.config?.models ?? [])

export const currentModel = computed(() =>
  models.value.find((m) => m.alias === store.model),
)

export const modelLabel = computed(() => currentModel.value?.display_name || store.model || '未连接')

export const effortOptions = computed(() => {
  const list = store.thinking?.support_efforts?.length
    ? [...store.thinking.support_efforts]
    : ['low', 'medium', 'high', 'xhigh']
  return [...list, 'off']
})

export const themes = computed(() => {
  const list = store.theme?.themes ?? []
  return list.length
    ? list
    : [
        { name: 'dark', displayName: '深色', base: 'dark' as const, colors: {}, source: 'builtin' as const },
        { name: 'light', displayName: '浅色', base: 'light' as const, colors: {}, source: 'builtin' as const },
      ]
})

export const usageView = computed(() => {
  const u = store.usage
  if (!u) return null
  const input = Number(u.input_token_count ?? 0) || 0
  const output = Number(u.output_token_count ?? 0) || 0
  if (!input && !output) return null
  return {
    input,
    output,
    total: Number(u.total_token_count ?? input + output) || input + output,
    cached: Number(u.cache_read_input_token_count ?? 0) || 0,
  }
})

export const socketLabel = computed(() => {
  if (store.connection === 'online') return 'rpc'
  if (store.connection === 'connecting') return '连接中'
  return '离线'
})

/** 窄屏才把侧栏当抽屉收起；桌面宽度下切 Bot/线程保持侧栏可见。 */
function maybeCloseSidebar(): void {
  if (window.innerWidth < 900) store.sidebarOpen = false
}

function ensureSession(): Session {
  const existing = currentSession.value
  if (existing) return existing
  const s = createSession(Date.now(), currentBot.value.id)
  store.sessions.unshift(s)
  store.currentId = s.id
  scheduleSave()
  return s
}

export function scheduleSave(): void {
  window.clearTimeout(saveTimer)
  saveTimer = window.setTimeout(() => {
    saveSessions(store.sessions, store.currentId, window.localStorage)
  }, 250)
}

function toast(message: string): void {
  store.toast = message
  window.clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => {
    store.toast = ''
  }, 3600)
}

// ── 连接与引导 ────────────────────────────────────────────────

client.onStatus = (status) => {
  store.connection = status
  if (status === 'offline') scheduleReconnect()
}

function scheduleReconnect(): void {
  window.clearTimeout(retryTimer)
  if (store.connection === 'online') return
  retryTimer = window.setTimeout(() => {
    void attemptConnect(true)
  }, RETRY_MS)
}

async function attemptConnect(silent = false): Promise<void> {
  if (connecting || store.connection === 'online') return
  connecting = true
  try {
    const boot = await client.boot()
    store.config = boot.config
    store.model = boot.model
    store.provider = boot.provider
    store.connection = 'online'
    store.bootError = ''
    // 后端可能刚重启：它内存里的 Bot 指令没了，下一次发送要重新 configure
    configured.clear()
    applyTheme(boot.theme)

    const th = await client.getThinking().catch(() => null)
    if (th) {
      store.thinking = th
      store.effort = th.effort || th.default_effort || ''
    }

    // 恢复上次选的模型（不同就切一次；切完刷新思考档位）
    const savedModel = window.localStorage.getItem(MODEL_KEY)
    if (savedModel && savedModel !== store.model && boot.config.models.some((m) => m.alias === savedModel)) {
      try {
        store.model = await client.setModel(savedModel)
        const next = await client.getThinking().catch(() => null)
        if (next) {
          store.thinking = next
          store.effort = next.effort || next.default_effort || ''
        }
      } catch {
        /* 保留默认模型 */
      }
    }

    // 恢复上次主题；桌面端默认走浅色（Grok Bot 的米白/黑），用户可在设置里换回深色
    const wantedTheme = window.localStorage.getItem(THEME_KEY) ?? 'light'
    if (wantedTheme !== boot.theme.current) {
      try {
        applyTheme(await client.setTheme(wantedTheme))
        window.localStorage.setItem(THEME_KEY, wantedTheme)
      } catch {
        /* 主题文件可能已被删，保留 boot 的色板 */
      }
    }

    ensureSession()
    scheduleSave()
  } catch (err) {
    store.connection = 'offline'
    if (!silent) {
      store.bootError = err instanceof Error ? err.message : String(err)
      toast(store.bootError)
    }
    scheduleReconnect()
  } finally {
    connecting = false
  }
}

export function boot(): void {
  if (!store.currentId && store.sessions.length) {
    store.currentId = sortSessions(store.sessions)[0]?.id ?? ''
  }
  ensureSession()
  void attemptConnect()
}

export function retry(): void {
  window.clearTimeout(retryTimer)
  store.connection = 'connecting'
  void attemptConnect()
}

// ── 主题 ──────────────────────────────────────────────────────

export function applyTheme(catalog: ThemeCatalog): void {
  store.theme = catalog
  const root = document.documentElement
  for (const [key, value] of Object.entries(catalog.colors)) {
    root.style.setProperty(`--c-${key}`, value)
  }
  root.dataset.themeBase = catalog.base
}

// ── 会话 ──────────────────────────────────────────────────────

export function newSession(botId = currentBot.value.id, force = false): void {
  const current = currentSession.value
  if (!force && current && current.turns.length === 0 && current.botId === botId) return
  // 切 Bot 时把没说过话的旧线程收掉，别在侧栏留一堆「新会话」
  if (force && current && current.turns.length === 0 && current.botId !== botId) {
    store.sessions = store.sessions.filter((s) => s.id !== current.id)
  }
  const s = createSession(Date.now(), botId)
  store.sessions.unshift(s)
  store.currentId = s.id
  maybeCloseSidebar()
  scheduleSave()
}

/** 点 Bot 头像：优先回到它最近的线程，没有就新开一条。 */
export function openBot(botId: string): void {
  const latest = sortSessions(store.sessions).find((s) => s.botId === botId)
  if (latest) {
    selectSession(latest.id)
    return
  }
  newSession(botId, true)
}

export function selectSession(id: string): void {
  if (id === store.currentId) return
  store.currentId = id
  maybeCloseSidebar()
  scheduleSave()
}

export function removeSession(id: string): void {
  store.sessions = deleteSession(store.sessions, id)
  if (store.currentId === id) {
    store.currentId = store.sessions[0]?.id ?? ''
    ensureSession()
  }
  scheduleSave()
}

export function renameSession(id: string, title: string): void {
  const s = store.sessions.find((item) => item.id === id)
  if (!s) return
  s.title = title.trim() || '新会话'
  s.updatedAt = Date.now()
  scheduleSave()
}

function persistBots(): void {
  saveBots(store.bots, window.localStorage)
}

export function openBotDialog(id = ''): void {
  store.editingBotId = id
  store.botDialogOpen = true
}

export function closeBotDialog(): void {
  store.botDialogOpen = false
  store.editingBotId = ''
}

export function saveBotProfile(input: {
  id?: string
  name: string
  role: string
  color: string
  shape: BotShape
  skills: BotSkill[]
  mcp: BotMcp[]
}): void {
  const name = input.name.trim()
  if (!name) return
  const existing = input.id ? store.bots.find((b) => b.id === input.id) : undefined
  if (existing) {
    existing.name = name
    existing.role = input.role.trim()
    existing.color = input.color
    existing.shape = input.shape
    existing.skills = input.skills.map((s) => ({ ...s }))
    existing.mcp = input.mcp.map((m) => ({
      ...m,
      args: [...m.args],
      env: { ...m.env },
      headers: { ...m.headers },
    }))
    // 角色/skills/MCP 改了：相关会话下一轮重新下发配置
    for (const s of store.sessions) {
      if (s.botId === existing.id) configured.delete(s.serverSid)
    }
    persistBots()
    closeBotDialog()
    return
  }
  const bot = makeBot({
    name,
    role: input.role,
    color: input.color,
    shape: input.shape,
    skills: input.skills.map((s) => ({ ...s })),
    mcp: input.mcp.map((m) => ({
      ...m,
      args: [...m.args],
      env: { ...m.env },
      headers: { ...m.headers },
    })),
  })
  store.bots.push(bot)
  persistBots()
  closeBotDialog()
  newSession(bot.id, true)
}

export function deleteBotProfile(id: string): void {
  if (store.bots.length <= 1) {
    toast('至少要保留一个 Bot')
    return
  }
  const index = store.bots.findIndex((b) => b.id === id)
  if (index < 0) return
  const fallback = store.bots.find((b) => b.id !== id)
  if (!fallback) return
  for (const s of store.sessions) {
    if (s.botId === id) {
      s.botId = fallback.id
      configured.delete(s.serverSid)
    }
  }
  store.bots.splice(index, 1)
  persistBots()
  scheduleSave()
  closeBotDialog()
}

export async function clearSession(): Promise<void> {
  const s = ensureSession()
  s.turns = []
  s.title = '新会话'
  s.updatedAt = Date.now()
  store.usage = null
  // agent/reset 会清掉服务端 Bot 指令；下一次发送必须重新 configure
  configured.delete(s.serverSid)
  try {
    await client.reset(s.serverSid)
  } catch {
    /* 离线也能清本地 */
  }
  scheduleSave()
}

export function toggleSidebar(): void {
  store.sidebarOpen = !store.sidebarOpen
}

/** 本地系统提示（命令结果 / 错误说明），不发给模型。 */
export function addSystemNote(text: string): void {
  const session = ensureSession()
  session.turns.push({
    id: newId('n'),
    role: 'system',
    text,
    thinking: [],
    tools: [],
    at: Date.now(),
  })
  session.updatedAt = Date.now()
  scheduleSave()
}

// ── 一轮对话 ──────────────────────────────────────────────────

function markTitle(session: Session): void {
  if (session.title === '新会话') session.title = titleFromTurns(session.turns)
}

function cleanMap(raw: Record<string, string>): Record<string, string> {
  const out: Record<string, string> = {}
  for (const [key, value] of Object.entries(raw)) {
    const k = key.trim()
    if (k && value.trim()) out[k] = value
  }
  return out
}

/** Bot 档案 → 后端 session/configure 的三块 payload。 */
function botPayload(bot: Bot): {
  instructions: string
  skills: Array<{ name: string; description: string; instructions: string }>
  mcp_servers: Record<string, Record<string, unknown>>
} {
  const byName = new Map<string, { name: string; description: string; instructions: string }>()
  for (const s of bot.skills) {
    const name = slugSkillName(s.name)
    if (!s.instructions.trim()) continue
    byName.set(name, {
      name,
      description: s.description.trim(),
      instructions: s.instructions.trim(),
    })
  }
  const mcp: Record<string, Record<string, unknown>> = {}
  for (const m of bot.mcp) {
    if (!m.enabled) continue
    const name = sanitizeMcpName(m.name)
    if (!name) continue
    const cfg: Record<string, unknown> = { continue_on_error: true }
    if (m.transport === 'http') {
      if (!m.url.trim()) continue
      cfg.url = m.url.trim()
      const headers = cleanMap(m.headers)
      if (Object.keys(headers).length) cfg.headers = headers
    } else {
      if (!m.command.trim()) continue
      cfg.command = m.command.trim()
      const args = m.args.map((a) => a.trim()).filter(Boolean)
      if (args.length) cfg.args = args
      const env = cleanMap(m.env)
      if (Object.keys(env).length) cfg.env = env
      if (m.cwd.trim()) cfg.cwd = m.cwd.trim()
    }
    mcp[name] = cfg
  }
  return {
    instructions: `你是「${bot.name}」。${bot.role}`.trim(),
    skills: [...byName.values()],
    mcp_servers: mcp,
  }
}

async function syncBot(session: Session): Promise<void> {
  if (store.connection !== 'online') return
  const bot = botFor(session)
  if (!bot) return
  const payload = botPayload(bot)
  const key = JSON.stringify(payload)
  if (configured.get(session.serverSid) === key) return
  try {
    await client.configure(session.serverSid, payload.instructions, payload.skills, payload.mcp_servers)
    configured.set(session.serverSid, key)
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err)
    toast(`Bot 配置失败：${msg}`)
    throw err
  }
}

export async function send(text: string, images: RawImage[] = []): Promise<void> {
  const prompt = text.trim()
  if ((!prompt && images.length === 0) || store.streaming) return
  if (store.connection !== 'online') {
    toast('后端未连接，正在重试…')
    retry()
    return
  }
  const session = ensureSession()
  try {
    await syncBot(session)
  } catch {
    return
  }
  const now = Date.now()
  const userTurn: Turn = {
    id: newId('u'),
    role: 'user',
    text: prompt || '（图片）',
    images: images.length ? images : undefined,
    thinking: [],
    tools: [],
    at: now,
  }
  const assistantRaw: Turn = {
    id: newId('a'),
    role: 'assistant',
    text: '',
    thinking: [],
    tools: [],
    at: now,
    streaming: true,
  }
  session.turns.push(userTurn, assistantRaw)
  // 必须拿 push 之后的响应式代理来改：raw 对象已被 Vue 代理，直接改 raw 不会触发渲染
  const assistant = session.turns[session.turns.length - 1] as Turn
  session.updatedAt = now
  markTitle(session)
  store.streaming = true
  store.usage = null
  scheduleSave()

  const thinking = (): { text: string; done: boolean } => {
    const last = assistant.thinking[assistant.thinking.length - 1]
    if (!last || last.done) {
      const block = { text: '', done: false }
      assistant.thinking.push(block)
      return block
    }
    return last
  }

  try {
    const result = await client.chat({
      session: session.serverSid,
      prompt,
      images: images.length ? images : undefined,
      handlers: {
        answerDelta: (delta) => {
          assistant.text += delta
          session.updatedAt = Date.now()
          scheduleSave()
        },
        thinkingDelta: (delta) => {
          thinking().text += delta
          scheduleSave()
        },
        thinkingEnd: () => {
          const last = assistant.thinking[assistant.thinking.length - 1]
          if (last) last.done = true
        },
        toolStart: (tool) => {
          assistant.tools.push({ ...tool })
          scheduleSave()
        },
        toolLine: (id, line) => {
          const tool = assistant.tools.find((t) => t.id === id)
          if (!tool) return
          tool.output = tool.output ? `${tool.output}\n${line}` : line
          scheduleSave()
        },
        toolEnd: (id, status) => {
          const tool = assistant.tools.find((t) => t.id === id)
          if (tool) tool.status = status
          scheduleSave()
        },
      },
    })
    if (result.usage) store.usage = result.usage
  } catch (err) {
    const code = err instanceof RpcError ? err.code : undefined
    if (code !== -32001) {
      assistant.error = err instanceof Error ? err.message : String(err)
    }
  } finally {
    assistant.streaming = false
    const lastThink = assistant.thinking[assistant.thinking.length - 1]
    if (lastThink && !lastThink.done) lastThink.done = true
    store.streaming = false
    session.updatedAt = Date.now()
    scheduleSave()
  }
}

export async function stop(): Promise<void> {
  const session = currentSession.value
  if (!session || !store.streaming) return
  await client.cancel(session.serverSid)
}

// ── 设置 ──────────────────────────────────────────────────────

export function openSettings(): void {
  store.settingsOpen = true
}

export function closeSettings(): void {
  store.settingsOpen = false
}

export async function setModel(alias: string): Promise<void> {
  if (!alias || alias === store.model) return
  try {
    store.model = await client.setModel(alias)
    window.localStorage.setItem(MODEL_KEY, store.model)
    const th = await client.getThinking().catch(() => null)
    if (th) {
      store.thinking = th
      store.effort = th.effort || th.default_effort || ''
    }
    toast(`已切换到 ${modelLabel.value}`)
  } catch (err) {
    toast(err instanceof Error ? err.message : String(err))
  }
}

export async function setEffort(effort: string): Promise<void> {
  if (!effort || effort === store.effort) return
  try {
    store.effort = await client.setThinking(effort)
  } catch (err) {
    toast(err instanceof Error ? err.message : String(err))
  }
}

export async function setThemeByName(name: string): Promise<void> {
  try {
    applyTheme(await client.setTheme(name))
    window.localStorage.setItem(THEME_KEY, name)
  } catch (err) {
    toast(err instanceof Error ? err.message : String(err))
  }
}

export function notify(message: string): void {
  toast(message)
}

/** 压缩当前会话上下文（/compact）：结果落系统提示，失败走 toast。 */
export async function compactContext(): Promise<void> {
  const session = ensureSession()
  if (store.streaming) {
    toast('本轮还在跑，等结束再压缩')
    return
  }
  try {
    const r = await client.compact(session.serverSid)
    if (r.compacted) {
      addSystemNote(`已压缩上下文：${r.before} 条消息 → ${r.after} 条（原始消息已丢弃，不可恢复）`)
    } else {
      toast(r.message || '无需压缩')
    }
  } catch (err) {
    toast(`压缩失败：${err instanceof Error ? err.message : String(err)}`)
  }
}
