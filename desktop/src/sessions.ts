/** 会话纯函数（标题、id、裁剪）+ 旧版 localStorage 持久化（已不再被 state 调用，保留纯函数供测试）。 */
import { DEFAULT_BOT_ID } from './bots'
import type { Session, Turn } from './types'

export const STORAGE_KEY = 'verse.desktop.sessions.v1'
export const CURRENT_KEY = 'verse.desktop.current.v1'
export const MAX_SESSIONS = 40

export type StorageLike = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>

export function newId(prefix: string): string {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`
}

export function createSession(now = Date.now(), botId = DEFAULT_BOT_ID): Session {
  return {
    id: newId('s'),
    serverSid: newId('vt'),
    botId,
    title: '新会话',
    createdAt: now,
    updatedAt: now,
    turns: [],
  }
}

/** 会话标题：第一条用户消息的第一行，最多 28 个字。 */
export function titleFromTurns(turns: Turn[]): string {
  const first = turns.find((t) => t.role === 'user' && t.text.trim())
  if (!first) return '新会话'
  const line = first.text.replace(/\s+/g, ' ').trim()
  return line.length > 28 ? `${line.slice(0, 28)}…` : line
}

function isTurn(value: unknown): value is Turn {
  if (!value || typeof value !== 'object') return false
  const t = value as Partial<Turn>
  return typeof t.id === 'string' && typeof t.role === 'string' && typeof t.text === 'string'
}

function normalizeSession(value: unknown): Session | null {
  if (!value || typeof value !== 'object') return null
  const s = value as Partial<Session>
  if (typeof s.id !== 'string' || typeof s.serverSid !== 'string') return null
  const turns = Array.isArray(s.turns) ? s.turns.filter(isTurn) : []
  return {
    id: s.id,
    serverSid: s.serverSid,
    botId: typeof s.botId === 'string' && s.botId ? s.botId : DEFAULT_BOT_ID,
    title: typeof s.title === 'string' && s.title ? s.title : titleFromTurns(turns),
    createdAt: typeof s.createdAt === 'number' ? s.createdAt : Date.now(),
    updatedAt: typeof s.updatedAt === 'number' ? s.updatedAt : Date.now(),
    turns,
  }
}

export function loadSessions(storage: StorageLike): { sessions: Session[]; currentId: string | null } {
  let sessions: Session[] = []
  try {
    const raw = storage.getItem(STORAGE_KEY)
    const parsed: unknown = raw ? JSON.parse(raw) : []
    if (Array.isArray(parsed)) {
      sessions = parsed.map(normalizeSession).filter((s): s is Session => s !== null)
    }
  } catch {
    sessions = []
  }
  const storedCurrent = storage.getItem(CURRENT_KEY)
  const currentId = storedCurrent && sessions.some((s) => s.id === storedCurrent) ? storedCurrent : null
  return { sessions: sessions.slice(0, MAX_SESSIONS), currentId }
}

/** 存盘；配额爆了就把图片丢掉再试一次（历史文字比图片重要）。返回是否成功。 */
export function saveSessions(sessions: Session[], currentId: string | null, storage: StorageLike): boolean {
  const write = (data: Session[]): boolean => {
    try {
      storage.setItem(STORAGE_KEY, JSON.stringify(data.slice(0, MAX_SESSIONS)))
      if (currentId) storage.setItem(CURRENT_KEY, currentId)
      return true
    } catch {
      return false
    }
  }
  if (write(sessions)) return true
  const slim = sessions.map((s) => ({
    ...s,
    turns: s.turns.map((t) => (t.images?.length ? { ...t, images: undefined } : t)),
  }))
  return write(slim)
}

export function deleteSession(sessions: Session[], id: string): Session[] {
  return sessions.filter((s) => s.id !== id)
}

export function sortSessions(sessions: Session[]): Session[] {
  return [...sessions].sort((a, b) => b.updatedAt - a.updatedAt)
}
