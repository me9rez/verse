/**
 * 桌面端的应用状态与动作（Vue reactive 单例）。
 *
 * 聊天流是「一条用户消息 + 一条 assistant 消息」：RPC 的增量事件直接落到
 * assistant.turns 里，视图只读 store，不自己拼协议。
 */
import { computed, reactive } from 'vue'
import {
  BOTS_KEY,
  createBot as makeBot,
  defaultBots,
  loadBots,
  mcpsForBot,
  sanitizeMcpName,
  skillsForBot,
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
  newId,
  sortSessions,
  titleFromTurns,
} from './sessions'
import type {
  ConfigView,
  RawImage,
  Session,
  ThemeCatalog,
  ThinkingInfo,
  TodoItem,
  Turn,
  Usage,
} from './types'

const RPC_URL = (import.meta.env.VITE_RPC_URL as string | undefined) ?? 'ws://127.0.0.1:8765'
const RETRY_MS = 4000

export const VERSION = '0.1.0'

export const store = reactive({
  sessions: [] as Session[],
  currentId: '',
  bots: defaultBots() as Bot[],
  skills: [] as BotSkill[],
  mcps: [] as BotMcp[],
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

// 持久化：会话元数据 → sessions.db；Bots/MCP/UI → config.toml；Skills → skills/

const client = new RpcClient(RPC_URL)
let connecting = false
let retryTimer: number | undefined
let toastTimer: number | undefined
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

/** 当前 Bot 生效的模型 / 思考等级（空 = 跟随全局）。 */
export const activeModelLabel = computed(() => {
  const ref = currentBot.value.model || store.model
  return models.value.find((m) => m.alias === ref)?.display_name || ref || '未连接'
})
export const activeEffortLabel = computed(() => currentBot.value.effort || store.effort || '默认')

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
  sessionSave(s)
  uiSet({ currentId: s.id })
  return s
}

// ── 持久化（appdata.toml 已取消）──────────────────────────────
// 会话元数据 → sessions.db（session/save · session/delete）
// Bots / MCP / UI 偏好 → 用户级 config.toml（bots/set · mcps/set · ui/set）
// Skills → skills/<id>/SKILL.md（skill/* 域）；消息内容 → strands 快照（session/messages）

/** 单条会话元数据落库（fire-and-forget；离线时静默跳过，下轮变更再存）。 */
const sessionSaveTimers = new Map<string, number>()

/** 流式更新用：同一会话 500ms 防抖落库，避免每 token 一次 RPC。 */
function scheduleSessionSave(s: Session): void {
  window.clearTimeout(sessionSaveTimers.get(s.id))
  sessionSaveTimers.set(s.id, window.setTimeout(() => {
    sessionSaveTimers.delete(s.id)
    sessionSave(s)
  }, 500))
}

function sessionSave(s: Session): void {
  if (store.connection !== 'online') return
  void client.sessionSave({
    id: s.id,
    serverSid: s.serverSid,
    botId: s.botId,
    title: s.title,
    createdAt: s.createdAt,
    updatedAt: s.updatedAt,
  }).catch((err) => console.warn('会话元数据保存失败', err))
}

function uiSet(patch: { currentId?: string; model?: string; theme?: string }): void {
  if (store.connection !== 'online') return
  void client.uiSet(patch).catch((err) => console.warn('UI 偏好保存失败', err))
}

function botsSet(): void {
  if (store.connection !== 'online') return
  void client.botsSet(store.bots).catch((err) => console.warn('Bot 档案保存失败', err))
}

function mcpsSet(): void {
  if (store.connection !== 'online') return
  void client.mcpsSet(store.mcps).catch((err) => console.warn('MCP 注册表保存失败', err))
}

/** 从 config.toml 视图灌入应用配置（bots / mcps；skills 来自 skill/list）。 */
function hydrateAppConfig(cfg: ConfigView, skills: BotSkill[]): void {
  store.skills = skills
  store.mcps = Array.isArray(cfg.mcps) ? (cfg.mcps as unknown as BotMcp[]) : []
  // Bot 走 loadBots 规范化：顺带把旧内联格式迁进全局注册表、过滤失效 id
  const rawBots = Array.isArray(cfg.bots) ? cfg.bots : []
  const fakeStorage: Pick<Storage, 'getItem'> = {
    getItem: (k) => (k === BOTS_KEY ? JSON.stringify(rawBots) : null),
  }
  const bots = rawBots.length
    ? loadBots(fakeStorage, { skills: store.skills, mcps: store.mcps })
    : defaultBots()
  if (!bots.some((b) => b.isMain)) bots[0]!.isMain = true
  store.bots = bots
}

/** 灌入会话元数据（turns 空，内容由 session/messages 懒加载）。 */
function hydrateSessions(list: Array<Record<string, unknown>>, ui: ConfigView['ui']): void {
  store.sessions = list.map((s) => ({ ...(s as unknown as Session), turns: [] }))
  const currentId = String(ui?.currentId ?? '')
  store.currentId = currentId && store.sessions.some((s) => s.id === currentId)
    ? currentId
    : sortSessions(store.sessions)[0]?.id ?? ''
}

// 懒加载去重：同一会话并发只发一次请求
const turnLoads = new Map<string, Promise<void>>()

/** 会话消息内容从后端快照按需拉取（元数据模式；已有本地轮次就跳过）。 */
function ensureTurns(session: Session | undefined): void {
  if (!session || session.turns.length || !session.serverSid) return
  if (!turnLoads.has(session.id)) {
    turnLoads.set(
      session.id,
      client.sessionMessages(session.serverSid).then((r) => {
        const s = store.sessions.find((x) => x.id === session.id)
        if (s && s.turns.length === 0) {
          const at = s.updatedAt
          s.turns = (r.turns ?? []).map((t) => ({
            id: String(t.id ?? ''),
            role: String(t.role) as Turn['role'],
            text: String(t.text ?? ''),
            images: Array.isArray(t.images) ? (t.images as RawImage[]) : [],
            thinking: Array.isArray(t.thinking) ? (t.thinking as Turn['thinking']) : [],
            tools: Array.isArray(t.tools) ? (t.tools as Turn['tools']) : [],
            todos: parseTodos(t.todos) ?? [],
            at,
          })) as Turn[]
        }
      }).catch((err) => {
        console.warn('会话轮次加载失败', err)
      }).finally(() => {
        turnLoads.delete(session.id)
      }),
    )
  }
}

export function toast(message: string): void {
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

    // Skills 先拉（appdata 不存 skills；Bot 档案里的启用 id 需要注册表先就位）
    let skillDefs: BotSkill[] = []
    try {
      skillDefs = ((await client.skillList()).skills ?? []) as BotSkill[]
    } catch {
      /* 后端老版本没有 skill/list → 空 */
    }

    // 应用配置（bots/mcps/ui）存 config.toml；会话元数据存 sessions.db
    hydrateAppConfig(boot.config, skillDefs)
    let sessionList: Array<Record<string, unknown>> = []
    try {
      sessionList = (await client.sessionList()).sessions ?? []
    } catch {
      /* 后端老版本没有 session/list → 空 */
    }
    hydrateSessions(sessionList, boot.config.ui)

    // 恢复上次选的模型（不同就切一次；切完刷新思考档位）
    const savedModel = String(boot.config.ui?.model ?? '')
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
    const wantedTheme = String(boot.config.ui?.theme ?? 'light') || 'light'
    if (wantedTheme !== boot.theme.current) {
      try {
        applyTheme(await client.setTheme(wantedTheme))
      } catch {
        /* 主题文件可能已被删，保留 boot 的色板 */
      }
    }

    ensureSession()
    // 元数据模式：当前会话的消息内容按需从快照拉
    ensureTurns(currentSession.value)
uiSet({ currentId: store.currentId })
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
  sessionSave(s)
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
  // 元数据模式：切到的会话若还没拉消息，就从快照取
  ensureTurns(currentSession.value)
  uiSet({ currentId: id })
}

export function removeSession(id: string): void {
  store.sessions = deleteSession(store.sessions, id)
  if (store.currentId === id) {
    store.currentId = store.sessions[0]?.id ?? ''
    ensureSession()
  }
  void client.sessionDelete(id).catch((err) => console.warn('会话删除失败', err))
  uiSet({ currentId: store.currentId })
}

export function renameSession(id: string, title: string): void {
  const s = store.sessions.find((item) => item.id === id)
  if (!s) return
  s.title = title.trim() || '新会话'
  s.updatedAt = Date.now()
  sessionSave(s)
}

function persistBots(): void {
  botsSet()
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
  skills: string[]
  mcp: string[]
  isMain: boolean
  model: string
  effort: string
  workspace?: string
}): void {
  const name = input.name.trim()
  if (!name) return
  if (store.bots.some((b) => b.id !== input.id && b.name === name)) {
    toast('Bot 名字不能重复（主 Bot 按名字调度）')
    return
  }
  const existing = input.id ? store.bots.find((b) => b.id === input.id) : undefined
  if (existing) {
    existing.name = name
    existing.role = input.role.trim()
    existing.color = input.color
    existing.shape = input.shape
    existing.skills = [...input.skills]
    existing.mcp = [...input.mcp]
    existing.isMain = input.isMain
    existing.model = input.model.trim()
    existing.effort = input.effort.trim()
    existing.workspace = (input.workspace ?? '').trim()
    if (existing.isMain) {
      for (const b of store.bots) if (b.id !== existing.id) b.isMain = false
    }
    // 任何 Bot 档案变化都可能影响主 Bot 的队友名单：所有会话下一轮重下发
    configured.clear()
    persistBots()
    closeBotDialog()
    return
  }
  const bot = makeBot({
    name,
    role: input.role,
    color: input.color,
    shape: input.shape,
    skills: [...input.skills],
    mcp: [...input.mcp],
    isMain: input.isMain,
    model: input.model,
    effort: input.effort,
    workspace: (input.workspace ?? '').trim(),
  })
  if (bot.isMain) {
    for (const b of store.bots) b.isMain = false
  }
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
  if (!store.bots.some((b) => b.isMain)) store.bots[0]!.isMain = true
  configured.clear()
  persistBots()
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
scheduleSessionSave(session)
}

// ── 一轮对话 ──────────────────────────────────────────────────

function markTitle(session: Session): void {
  if (session.title === '新会话') session.title = titleFromTurns(session.turns)
}

function parseTodos(raw: unknown): TodoItem[] | null {
  if (!Array.isArray(raw)) return null
  const out: TodoItem[] = []
  for (const item of raw) {
    if (!item || typeof item !== 'object') continue
    const value = item as Record<string, unknown>
    const content = typeof value.content === 'string' ? value.content.trim() : ''
    if (!content) continue
    const status = value.status
    out.push({
      content,
      activeForm: typeof value.activeForm === 'string' ? value.activeForm : '',
      status:
        status === 'in_progress' || status === 'completed' || status === 'pending'
          ? status
          : 'pending',
    })
  }
  return out
}

function cleanMap(raw: Record<string, string>): Record<string, string> {
  const out: Record<string, string> = {}
  for (const [key, value] of Object.entries(raw)) {
    const k = key.trim()
    if (k && value.trim()) out[k] = value
  }
  return out
}

type BotProfilePayload = {
  name: string
  instructions: string
  skills: Array<{ name: string; description: string; instructions: string }>
  mcp_servers: Record<string, Record<string, unknown>>
  model: string
  effort: string
  workspace: string
}

/** 单个 Bot 的 profile（主 Bot 的队友名单复用同一份结构）。 */
function profileFor(bot: Bot): BotProfilePayload {
  const byName = new Map<string, { name: string; description: string; instructions: string }>()
  for (const s of skillsForBot(bot, store.skills)) {
    const name = slugSkillName(s.name)
    if (!s.instructions.trim()) continue
    byName.set(name, {
      name,
      description: s.description.trim(),
      instructions: s.instructions.trim(),
    })
  }
  const mcp: Record<string, Record<string, unknown>> = {}
  for (const m of mcpsForBot(bot, store.mcps)) {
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
    name: bot.name,
    instructions: `你是「${bot.name}」。${bot.role}`.trim(),
    skills: [...byName.values()],
    mcp_servers: mcp,
    model: bot.model,
    effort: bot.effort,
    workspace: bot.workspace ?? '',
  }
}

/** 当前 Bot 的配置；主 Bot 额外带上「其他 Bot」的档案。 */
function botPayload(bot: Bot): BotProfilePayload & {
  is_main: boolean
  bots: BotProfilePayload[]
} {
  const profile = profileFor(bot)
  return {
    ...profile,
    is_main: bot.isMain,
    bots: bot.isMain
      ? store.bots.filter((b) => b.id !== bot.id).map(profileFor)
      : [],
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
    await client.configure(
      session.serverSid,
      payload.instructions,
      payload.skills,
      payload.mcp_servers,
      payload.is_main,
      payload.bots,
      payload.model,
      payload.effort,
      payload.workspace,
    )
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
  scheduleSessionSave(session)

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
scheduleSessionSave(session)
        },
        thinkingDelta: (delta) => {
          thinking().text += delta
scheduleSessionSave(session)
        },
        thinkingEnd: () => {
          const last = assistant.thinking[assistant.thinking.length - 1]
          if (last) last.done = true
        },
        toolStart: (tool) => {
          assistant.tools.push({ ...tool })
          if (tool.name === 'todo_write') {
            const todos = parseTodos(tool.params?.todos)
            if (todos) assistant.todos = todos
          }
scheduleSessionSave(session)
        },
        toolLine: (id, line) => {
          const tool = assistant.tools.find((t) => t.id === id)
          if (!tool) return
          tool.output = tool.output ? `${tool.output}\n${line}` : line
scheduleSessionSave(session)
        },
        toolEnd: (id, status) => {
          const tool = assistant.tools.find((t) => t.id === id)
          if (tool) tool.status = status
scheduleSessionSave(session)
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
scheduleSessionSave(session)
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
uiSet({ model: store.model })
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
uiSet({ theme: name })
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

// ── 提供商 / 模型配置 ─────────────────────────────────────────

async function refreshConfig(): Promise<void> {
  const boot = await client.configGet()
  store.config = boot.config
}

function fail(scope: string, err: unknown): never {
  const msg = err instanceof Error ? err.message : String(err)
  toast(`${scope}失败：${msg}`)
  throw err
}

export async function saveProvider(p: {
  name: string
  type: string
  base_url: string
  api_key: string
}): Promise<void> {
  try {
    await client.providerSet(p)
    await refreshConfig()
    toast(`提供商 ${p.name} 已保存（写入用户级 config.toml）`)
  } catch (err) {
    fail('保存提供商', err)
  }
}

export async function deleteProvider(name: string): Promise<void> {
  try {
    await client.providerDelete(name)
    await refreshConfig()
    toast(`提供商 ${name} 已删除`)
  } catch (err) {
    fail('删除提供商', err)
  }
}

/** 拉取提供商的模型 id 列表（GET {base_url}/models）；失败 toast 并返回空数组。 */
export async function fetchProviderModels(p: {
  name?: string
  base_url?: string
  api_key?: string
}): Promise<string[]> {
  try {
    const r = await client.providerModels(p)
    return r.models ?? []
  } catch (err) {
    toast(`拉取模型列表失败：${err instanceof Error ? err.message : String(err)}`)
    return []
  }
}

export async function saveModelConfig(p: {
  alias: string
  provider: string
  model: string
  display_name: string
  max_context_size: number | null
  max_output_size: number | null
  capabilities: string[]
  support_efforts: string[]
  default_effort: string
  off_effort: string
}): Promise<void> {
  try {
    await client.modelSetConfig(p)
    await refreshConfig()
    toast(`模型 ${p.alias} 已保存`)
  } catch (err) {
    fail('保存模型', err)
  }
}

export async function deleteModelConfig(alias: string): Promise<void> {
  try {
    await client.modelConfigDelete(alias)
    await refreshConfig()
    toast(`模型 ${alias} 已删除`)
  } catch (err) {
    fail('删除模型', err)
  }
}

// ── 全局 Skills / MCP 注册表 ─────────────────────────────────

function persistRegistry(): void {
  mcpsSet()
  // 定义变了 → 解析出的 session payload 变了：所有会话下一轮重下发
  configured.clear()
}

/** 保存 Skill → 后端 skills/<id>/SKILL.md（RPC）；成功后用服务端回传的全表刷新。 */
export async function saveSkillDef(input: {
  id?: string
  name: string
  description: string
  instructions: string
}): Promise<void> {
  const name = slugSkillName(input.name)
  if (!name || !input.instructions.trim()) return
  try {
    const r = await client.skillSave({
      id: input.id,
      name,
      description: input.description.trim(),
      instructions: input.instructions.trim(),
    })
    store.skills = (r.skills ?? []) as BotSkill[]
    configured.clear()   // 注册表变了 → session payload 变，下一轮重下发
    toast(`Skill ${name} 已保存`)
  } catch (err) {
    fail('保存 Skill', err)
  }
}

/** 删除 Skill（后端目录 + 所有 Bot 的启用列表），RPC；成功后刷新全表。 */
export async function deleteSkillDef(id: string): Promise<void> {
  const index = store.skills.findIndex((s) => s.id === id)
  if (index < 0) return
  const name = store.skills[index]?.name ?? id
  try {
    const r = await client.skillDelete(id)
    if (r.deleted) {
      store.skills = (r.skills ?? []) as BotSkill[]
      // 从所有 Bot 的启用列表里摘掉
      for (const b of store.bots) b.skills = b.skills.filter((sid) => sid !== id)
      configured.clear()
      persistBots()
      toast(`Skill ${name} 已删除`)
    }
  } catch (err) {
    fail('删除 Skill', err)
  }
}

export function saveMcpDef(input: BotMcp): void {
  const def: BotMcp = {
    ...input,
    name: sanitizeMcpName(input.name),
    command: input.command.trim(),
    url: input.url.trim(),
    args: input.args.map((a) => a.trim()).filter(Boolean),
  }
  if (!def.name || (def.transport === 'http' ? !def.url : !def.command)) {
    toast('MCP 名字和命令/URL 不能为空')
    return
  }
  const index = store.mcps.findIndex((m) => m.id === def.id)
  if (index >= 0) store.mcps[index] = def
  else store.mcps.push(def)
  persistRegistry()
  toast(`MCP ${def.name} 已保存`)
}

export function deleteMcpDef(id: string): void {
  const index = store.mcps.findIndex((m) => m.id === id)
  if (index < 0) return
  const name = store.mcps[index]?.name ?? id
  store.mcps.splice(index, 1)
  for (const b of store.bots) b.mcp = b.mcp.filter((mid) => mid !== id)
  persistRegistry()
  persistBots()
  toast(`MCP ${name} 已删除`)
}
