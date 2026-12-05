import { describe, expect, test } from 'vitest'
import {
  BOTS_KEY,
  createBot,
  defaultBots,
  loadBots,
  sanitizeMcpName,
  saveBots,
  slugSkillName,
  type Bot,
} from '../src/bots'

class Memory {
  data = new Map<string, string>()
  getItem(k: string): string | null {
    return this.data.get(k) ?? null
  }
  setItem(k: string, v: string): void {
    this.data.set(k, v)
  }
}

describe('bots', () => {
  test('默认四个 Bot，id 唯一且有职责', () => {
    const list = defaultBots(100)
    expect(list).toHaveLength(4)
    expect(new Set(list.map((b) => b.id)).size).toBe(4)
    expect(list.every((b) => b.name && b.role)).toBe(true)
    expect(list[0]?.id).toBe('bot-chief')
  })

  test('createBot 生成合法档案', () => {
    const bot = createBot({ name: '  Reviewer  ', role: ' 看测试 ', now: 9 })
    expect(bot.name).toBe('Reviewer')
    expect(bot.role).toBe('看测试')
    expect(bot.createdAt).toBe(9)
    expect(bot.color).toMatch(/^#[0-9A-F]{6}$/i)
    expect(['blob', 'star', 'flower', 'cloud', 'drop', 'hex', 'egg', 'burst']).toContain(bot.shape)
  })

  test('存盘 / 读回 / 坏数据回退默认', () => {
    const storage = new Memory()
    const bot = createBot({ name: 'Ops', role: '跑流程' })
    expect(saveBots([bot], storage)).toBe(true)
    expect(loadBots(storage).map((b: Bot) => b.name)).toEqual(['Ops'])

    storage.setItem(BOTS_KEY, '{oops')
    expect(loadBots(storage)).toHaveLength(4)
    storage.setItem(BOTS_KEY, JSON.stringify([{ name: 'no-id' }]))
    expect(loadBots(storage)).toHaveLength(4)
  })

  test('skill / MCP 名字收敛到后端规则', () => {
    expect(slugSkillName('Code Review!')).toBe('code-review')
    expect(slugSkillName('发布检查')).toMatch(/^skill-/)
    expect(sanitizeMcpName('my server')).toBe('my-server')
    expect(sanitizeMcpName('  ')).toMatch(/^server-/)
    expect(sanitizeMcpName('bad name!')).toBe('bad-name-')
  })

  test('未知 shape 回退 blob，旧 Bot 补空 skills/mcp', () => {
    const storage = new Memory()
    storage.setItem(BOTS_KEY, JSON.stringify([{ id: 'x', name: 'X', shape: 'nope', color: '#123456' }]))
    const bot = loadBots(storage)[0]
    expect(bot?.shape).toBe('blob')
    expect(bot?.skills).toEqual([])
    expect(bot?.mcp).toEqual([])
  })

  test('skills / mcp 持久化与坏项过滤', () => {
    const storage = new Memory()
    const bot = createBot({
      name: 'Ops',
      skills: [{ id: 's1', name: 'deploy', description: '发布', instructions: '先跑测试。' }],
      mcp: [{
        id: 'm1', name: 'fs', transport: 'stdio', command: 'npx', args: ['-y', 'server'],
        env: { A: '1' }, cwd: '', url: '', headers: {}, enabled: true,
      }],
    })
    expect(saveBots([bot], storage)).toBe(true)
    const loaded = loadBots(storage)[0]
    expect(loaded?.skills[0]?.name).toBe('deploy')
    expect(loaded?.mcp[0]?.command).toBe('npx')
    expect(loaded?.mcp[0]?.env).toEqual({ A: '1' })

    storage.setItem(BOTS_KEY, JSON.stringify([{ id: 'x', name: 'X', skills: [{ name: 'no-instructions' }], mcp: [{ name: '' }] }]))
    const fallback = loadBots(storage)[0]
    expect(fallback?.skills).toEqual([])
    expect(fallback?.mcp).toEqual([])
  })
})
