/**
 * Bot（AI 队友）档案：桌面端的人物设定，绑定到会话。
 *
 * 与 Grok Bot 对齐：每个 Bot 有名字、职责、头像形状/颜色；切换 Bot = 切换它的线程。
 * 职责会通过后端 `session/configure` 追加进该会话的 system prompt（不覆盖工作区边界）。
 *
 * Skills / MCP servers 是**全局注册表**（随应用数据存后端 appdata.json），Bot 只保存
 * 启用的 id 列表——定义一处维护，多个 Bot 复用；旧格式（内联对象）在 loadBots 时迁移。
 */
export type BotShape = 'blob' | 'star' | 'flower' | 'cloud' | 'drop' | 'hex' | 'egg' | 'burst'

/** 全局 Skill 定义（内联 Agent Skill：SKILL.md 的 name/description/instructions 三件套）。 */
export type BotSkill = {
  id: string
  /** kebab-case；后端按 Agent Skill 的 name 校验 */
  name: string
  description: string
  instructions: string
}

export type BotMcpTransport = 'stdio' | 'http'

/** 全局 MCP server 定义（Bot 启用它才会进 session/configure）。 */
export type BotMcp = {
  id: string
  /** 工具前缀名；后端要求字母/数字/下划线/连字符 */
  name: string
  transport: BotMcpTransport
  command: string
  args: string[]
  env: Record<string, string>
  cwd: string
  url: string
  headers: Record<string, string>
  enabled: boolean
}

export type SkillRegistry = { skills: BotSkill[]; mcps: BotMcp[] }

export type Bot = {
  id: string
  name: string
  role: string
  color: string
  shape: BotShape
  /** 启用的全局 skill id 列表 */
  skills: string[]
  /** 启用的全局 MCP server id 列表 */
  mcp: string[]
  /** 主 Bot：可以 list_bots / delegate_to_bot / assign_tasks 调度其他 Bot */
  isMain: boolean
  /** 空 = 跟随设置页的全局模型 */
  model: string
  /** 空 = 跟随设置页的全局思考档位 */
  effort: string
  /** 本 Bot 的默认工作区（绝对路径）；空 = 全局 gateway.workspace */
  workspace: string
  createdAt: number
}

export const BOTS_KEY = 'verse.desktop.bots.v1'
export const SKILLS_KEY = 'verse.desktop.skills.v1'
export const MCPS_KEY = 'verse.desktop.mcps.v1'

export const BOT_COLORS = [
  '#8B5CF6',
  '#3B82F6',
  '#10B981',
  '#F59E0B',
  '#EF4444',
  '#EC4899',
  '#14B8A6',
  '#A16207',
]

export const BOT_SHAPES: BotShape[] = ['blob', 'star', 'flower', 'cloud', 'drop', 'hex', 'egg', 'burst']

export const DEFAULT_BOT_ID = 'bot-chief'

export function defaultBots(now = Date.now()): Bot[] {
  return [
    {
      id: DEFAULT_BOT_ID,
      name: 'Chief of staff',
      role: '统筹任务：先澄清目标、拆解步骤，然后直接推进并汇报结果。',
      color: '#8B5CF6',
      shape: 'blob',
      skills: [],
      mcp: [],
      isMain: true,
      model: '',
      effort: '',
      workspace: '',
      createdAt: now,
    },
    {
      id: 'bot-builder',
      name: 'Builder',
      role: '负责写代码与改文件：先读相关文件，再小步修改，最后说明改了哪里、怎么验证。',
      color: '#10B981',
      shape: 'cloud',
      skills: [],
      mcp: [],
      isMain: false,
      model: '',
      effort: '',
      workspace: '',
      createdAt: now + 1,
    },
    {
      id: 'bot-scout',
      name: 'Code Scout',
      role: '负责探索仓库：快速定位相关文件、解释架构与数据流；只读不改代码。',
      color: '#3B82F6',
      shape: 'drop',
      skills: [],
      mcp: [],
      isMain: false,
      model: '',
      effort: '',
      workspace: '',
      createdAt: now + 2,
    },
    {
      id: 'bot-reviewer',
      name: 'Reviewer',
      role: '负责审查：找 bug、边界条件、测试缺口，给出可执行的修改建议。',
      color: '#F59E0B',
      shape: 'star',
      skills: [],
      mcp: [],
      isMain: false,
      model: '',
      effort: '',
      workspace: '',
      createdAt: now + 3,
    },
  ]
}

export function botId(): string {
  return `bot-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 5)}`
}

export function uid(prefix: string): string {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`
}

/** 把用户输入收敛成后端要求的 kebab-case（`Code Review` → `code-review`）。 */
export function slugSkillName(name: string): string {
  const slug = name
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 64)
  return slug || `skill-${Date.now().toString(36)}`
}

/** MCP server 名会变成工具前缀：只留字母/数字/下划线/连字符。 */
export function sanitizeMcpName(name: string): string {
  const clean = name
    .trim()
    .replace(/[^A-Za-z0-9_-]+/g, '-')
    .replace(/^[^A-Za-z0-9]+/, '')
    .slice(0, 64)
  return clean || `server-${Date.now().toString(36)}`
}

export function createBot(init: {
  name: string
  role?: string
  color?: string
  shape?: BotShape
  skills?: string[]
  mcp?: string[]
  isMain?: boolean
  model?: string
  effort?: string
  workspace?: string
  now?: number
}): Bot {
  const now = init.now ?? Date.now()
  return {
    id: botId(),
    name: init.name.trim() || 'New Bot',
    role: (init.role ?? '').trim(),
    color: init.color ?? BOT_COLORS[Math.floor(Math.random() * BOT_COLORS.length)] ?? '#8B5CF6',
    shape: init.shape ?? BOT_SHAPES[Math.floor(Math.random() * BOT_SHAPES.length)] ?? 'blob',
    skills: init.skills ?? [],
    mcp: init.mcp ?? [],
    isMain: init.isMain === true,
    model: (init.model ?? '').trim(),
    effort: (init.effort ?? '').trim(),
    workspace: (init.workspace ?? '').trim(),
    createdAt: now,
  }
}

function asRecord(value: unknown): Record<string, string> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return {}
  const out: Record<string, string> = {}
  for (const [k, v] of Object.entries(value)) {
    if (typeof v === 'string') out[k] = v
  }
  return out
}

function normalizeSkill(value: unknown): BotSkill | null {
  if (!value || typeof value !== 'object') return null
  const s = value as Partial<BotSkill>
  if (typeof s.name !== 'string' || typeof s.instructions !== 'string') return null
  return {
    id: typeof s.id === 'string' ? s.id : uid('skill'),
    name: s.name.trim(),
    description: typeof s.description === 'string' ? s.description : '',
    instructions: s.instructions,
  }
}

function normalizeMcp(value: unknown): BotMcp | null {
  if (!value || typeof value !== 'object') return null
  const m = value as Partial<BotMcp>
  if (typeof m.name !== 'string' || !m.name.trim()) return null
  return {
    id: typeof m.id === 'string' ? m.id : uid('mcp'),
    name: m.name.trim(),
    transport: m.transport === 'http' ? 'http' : 'stdio',
    command: typeof m.command === 'string' ? m.command : '',
    args: Array.isArray(m.args) ? m.args.filter((a): a is string => typeof a === 'string') : [],
    env: asRecord(m.env),
    cwd: typeof m.cwd === 'string' ? m.cwd : '',
    url: typeof m.url === 'string' ? m.url : '',
    headers: asRecord(m.headers),
    enabled: m.enabled !== false,
  }
}

function normalizeBot(value: unknown, registry: SkillRegistry): Bot | null {
  if (!value || typeof value !== 'object') return null
  const b = value as Partial<Bot>
  if (typeof b.id !== 'string' || typeof b.name !== 'string' || !b.name.trim()) return null

  const skillIds: string[] = []
  if (Array.isArray(b.skills)) {
    for (const item of b.skills) {
      if (typeof item === 'string') {
        // 新格式：id 引用；只保留注册表里真实存在的
        if (registry.skills.some((s) => s.id === item)) skillIds.push(item)
        continue
      }
      // 旧格式（内联对象）→ 迁入全局注册表，Bot 改存 id
      const def = normalizeSkill(item)
      if (!def || !def.instructions.trim()) continue
      const existing = registry.skills.find((s) => s.name === def.name)
      if (existing) {
        skillIds.push(existing.id)
      } else {
        registry.skills.push(def)
        skillIds.push(def.id)
      }
    }
  }

  const mcpIds: string[] = []
  if (Array.isArray(b.mcp)) {
    for (const item of b.mcp) {
      if (typeof item === 'string') {
        if (registry.mcps.some((m) => m.id === item)) mcpIds.push(item)
        continue
      }
      const def = normalizeMcp(item)
      if (!def || !(def.transport === 'http' ? def.url : def.command)) continue
      const existing = registry.mcps.find((m) => m.name === def.name)
      if (existing) {
        mcpIds.push(existing.id)
      } else {
        registry.mcps.push(def)
        mcpIds.push(def.id)
      }
    }
  }

  return {
    id: b.id,
    name: b.name.trim(),
    role: typeof b.role === 'string' ? b.role : '',
    color: typeof b.color === 'string' ? b.color : '#8B5CF6',
    shape: BOT_SHAPES.includes(b.shape as BotShape) ? (b.shape as BotShape) : 'blob',
    skills: skillIds,
    mcp: mcpIds,
    isMain: b.isMain === true,
    model: typeof b.model === 'string' ? b.model : '',
    effort: typeof b.effort === 'string' ? b.effort : '',
    workspace: typeof b.workspace === 'string' ? b.workspace : '',
    createdAt: typeof b.createdAt === 'number' ? b.createdAt : Date.now(),
  }
}

export function loadBots(storage: Pick<Storage, 'getItem'>, registry?: SkillRegistry): Bot[] {
  try {
    const raw = storage.getItem(BOTS_KEY)
    if (!raw) return defaultBots()
    const parsed: unknown = JSON.parse(raw)
    const reg = registry ?? { skills: [], mcps: [] }
    const list = Array.isArray(parsed)
      ? parsed.map((v) => normalizeBot(v, reg)).filter((b): b is Bot => b !== null)
      : []
    if (!list.length) return defaultBots()
    if (!list.some((b) => b.isMain)) list[0]!.isMain = true
    return list
  } catch {
    return defaultBots()
  }
}

export function saveBots(bots: Bot[], storage: Pick<Storage, 'setItem'>): boolean {
  try {
    storage.setItem(BOTS_KEY, JSON.stringify(bots))
    return true
  } catch {
    return false
  }
}

// ── 全局 Skills / MCP 注册表 ─────────────────────────────────

export function loadSkills(storage: Pick<Storage, 'getItem'>): BotSkill[] {
  try {
    const raw = storage.getItem(SKILLS_KEY)
    if (!raw) return []
    const parsed: unknown = JSON.parse(raw)
    return Array.isArray(parsed)
      ? parsed.map(normalizeSkill).filter((s): s is BotSkill => s !== null)
      : []
  } catch {
    return []
  }
}

export function saveSkills(defs: BotSkill[], storage: Pick<Storage, 'setItem'>): boolean {
  try {
    storage.setItem(SKILLS_KEY, JSON.stringify(defs))
    return true
  } catch {
    return false
  }
}

export function loadMcps(storage: Pick<Storage, 'getItem'>): BotMcp[] {
  try {
    const raw = storage.getItem(MCPS_KEY)
    if (!raw) return []
    const parsed: unknown = JSON.parse(raw)
    return Array.isArray(parsed)
      ? parsed.map(normalizeMcp).filter((m): m is BotMcp => m !== null)
      : []
  } catch {
    return []
  }
}

export function saveMcps(defs: BotMcp[], storage: Pick<Storage, 'setItem'>): boolean {
  try {
    storage.setItem(MCPS_KEY, JSON.stringify(defs))
    return true
  } catch {
    return false
  }
}

/** Bot 启用的 skill 定义（按 id 引用全局注册表）。 */
export function skillsForBot(bot: Pick<Bot, 'skills'>, defs: BotSkill[]): BotSkill[] {
  const byId = new Map(defs.map((s) => [s.id, s]))
  return bot.skills.map((id) => byId.get(id)).filter((s): s is BotSkill => s !== undefined)
}

/** Bot 启用的 MCP 定义。 */
export function mcpsForBot(bot: Pick<Bot, 'mcp'>, defs: BotMcp[]): BotMcp[] {
  const byId = new Map(defs.map((m) => [m.id, m]))
  return bot.mcp.map((id) => byId.get(id)).filter((m): m is BotMcp => m !== undefined)
}

/** 每个 Bot 的线程图标：Grok Bot 的侧栏是彩色小方块，这里用同一颗 avatar 缩小版。 */
export function botInitial(name: string): string {
  return name.trim().slice(0, 1).toUpperCase() || 'B'
}
