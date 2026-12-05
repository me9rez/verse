/**
 * Bot（AI 队友）档案：桌面端的人物设定，绑定到会话。
 *
 * 与 Grok Bot 对齐：每个 Bot 有名字、职责、头像形状/颜色；切换 Bot = 切换它的线程。
 * 职责会通过后端 `session/configure` 追加进该会话的 system prompt（不覆盖工作区边界）。
 */
export type BotShape = 'blob' | 'star' | 'flower' | 'cloud' | 'drop' | 'hex' | 'egg' | 'burst'

export type BotSkill = {
  id: string
  /** kebab-case；后端按 Agent Skill 的 name 校验 */
  name: string
  description: string
  instructions: string
}

export type BotMcpTransport = 'stdio' | 'http'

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

export type Bot = {
  id: string
  name: string
  role: string
  color: string
  shape: BotShape
  skills: BotSkill[]
  mcp: BotMcp[]
  createdAt: number
}

export const BOTS_KEY = 'verse.desktop.bots.v1'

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
  skills?: BotSkill[]
  mcp?: BotMcp[]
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

function normalize(value: unknown): Bot | null {
  if (!value || typeof value !== 'object') return null
  const b = value as Partial<Bot>
  if (typeof b.id !== 'string' || typeof b.name !== 'string' || !b.name.trim()) return null
  return {
    id: b.id,
    name: b.name.trim(),
    role: typeof b.role === 'string' ? b.role : '',
    color: typeof b.color === 'string' ? b.color : '#8B5CF6',
    shape: BOT_SHAPES.includes(b.shape as BotShape) ? (b.shape as BotShape) : 'blob',
    skills: Array.isArray(b.skills)
      ? b.skills.map(normalizeSkill).filter((s): s is BotSkill => s !== null)
      : [],
    mcp: Array.isArray(b.mcp) ? b.mcp.map(normalizeMcp).filter((m): m is BotMcp => m !== null) : [],
    createdAt: typeof b.createdAt === 'number' ? b.createdAt : Date.now(),
  }
}

export function loadBots(storage: Pick<Storage, 'getItem'>): Bot[] {
  try {
    const raw = storage.getItem(BOTS_KEY)
    if (!raw) return defaultBots()
    const parsed: unknown = JSON.parse(raw)
    const list = Array.isArray(parsed) ? parsed.map(normalize).filter((b): b is Bot => b !== null) : []
    return list.length ? list : defaultBots()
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

/** 每个 Bot 的线程图标：Grok Bot 的侧栏是彩色小方块，这里用同一颗 avatar 缩小版。 */
export function botInitial(name: string): string {
  return name.trim().slice(0, 1).toUpperCase() || 'B'
}
