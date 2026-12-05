import { describe, expect, test } from 'vitest'
import {
  createSession,
  deleteSession,
  loadSessions,
  saveSessions,
  sortSessions,
  STORAGE_KEY,
  titleFromTurns,
  type StorageLike,
} from '../src/sessions'
import type { Session, Turn } from '../src/types'

class MemoryStorage implements StorageLike {
  data = new Map<string, string>()
  fail = false
  getItem(key: string): string | null {
    return this.data.get(key) ?? null
  }
  setItem(key: string, value: string): void {
    if (this.fail) throw new Error('quota')
    this.data.set(key, value)
  }
  removeItem(key: string): void {
    this.data.delete(key)
  }
}

function turn(role: Turn['role'], text: string, images?: Turn['images']): Turn {
  return { id: `${role}-${text}`, role, text, images, thinking: [], tools: [], at: Date.now() }
}

describe('sessions', () => {
  test('新会话带默认 Bot，旧数据补 botId', () => {
    const s = createSession(1)
    expect(s.botId).toBe('bot-chief')
    const storage = new MemoryStorage()
    storage.setItem(
      STORAGE_KEY,
      JSON.stringify([{ id: 'old', serverSid: 'old-sid', title: '旧', createdAt: 1, updatedAt: 1, turns: [] }]),
    )
    expect(loadSessions(storage).sessions[0]?.botId).toBe('bot-chief')
  })

  test('标题取第一条用户消息并截断', () => {
    const s = createSession(1000)
    s.turns.push(turn('user', '  帮我\n重构这个仓库的前端，改成桌面应用，最好保留现有协议和会话历史  '))
    const line = '帮我 重构这个仓库的前端，改成桌面应用，最好保留现有协议和会话历史'
    expect(titleFromTurns(s.turns)).toBe(`${line.slice(0, 28)}…`)
    expect(titleFromTurns([turn('assistant', 'hi')])).toBe('新会话')
  })

  test('存盘 / 读回 / 当前会话', () => {
    const storage = new MemoryStorage()
    const a = createSession(1)
    const b = createSession(2)
    expect(saveSessions([a, b], b.id, storage)).toBe(true)
    const loaded = loadSessions(storage)
    expect(loaded.sessions.map((s) => s.id)).toEqual([a.id, b.id])
    expect(loaded.currentId).toBe(b.id)
    expect(storage.data.has(STORAGE_KEY)).toBe(true)
  })

  test('坏数据不会炸，当前会话失效则回退', () => {
    const storage = new MemoryStorage()
    storage.setItem(STORAGE_KEY, '{oops')
    expect(loadSessions(storage)).toEqual({ sessions: [], currentId: null })
  })

  test('配额爆掉时丢掉图片再存一次', () => {
    const storage = new MemoryStorage()
    const s = createSession(1)
    s.turns.push(turn('user', '看图', [{ media_type: 'image/png', data: 'AAAA' }]))
    let calls = 0
    const original = storage.setItem.bind(storage)
    storage.setItem = (key, value) => {
      calls++
      if (calls === 1) throw new Error('quota') // 第一次（整份）失败，第二次（去图）成功
      original(key, value)
    }
    expect(saveSessions([s], s.id, storage)).toBe(true)
    const loaded = loadSessions(storage).sessions[0] as Session
    expect(loaded.turns[0]?.images).toBeUndefined()
  })

  test('删除与会话排序', () => {
    const a = createSession(1)
    const b = createSession(2)
    a.updatedAt = 10
    b.updatedAt = 20
    expect(sortSessions([a, b]).map((s) => s.id)).toEqual([b.id, a.id])
    expect(deleteSession([a, b], a.id).map((s) => s.id)).toEqual([b.id])
  })
})
