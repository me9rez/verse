import { describe, expect, test } from 'vitest'
import {
  BOTS_KEY,
  MCPS_KEY,
  SKILLS_KEY,
  createBot,
  defaultBots,
  loadBots,
  loadMcps,
  loadSkills,
  mcpsForBot,
  sanitizeMcpName,
  saveBots,
  skillsForBot,
  slugSkillName,
  type Bot,
  type SkillRegistry,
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
    expect(list[0]?.isMain).toBe(true)
    expect(list.filter((b) => b.isMain)).toHaveLength(1)
  })

  test('createBot 生成合法档案', () => {
    const bot = createBot({ name: '  Reviewer  ', role: ' 看测试 ', now: 9 })
    expect(bot.name).toBe('Reviewer')
    expect(bot.role).toBe('看测试')
    expect(bot.createdAt).toBe(9)
    expect(bot.isMain).toBe(false)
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
    // 旧 Bot 没有主标记时，第一个升级为主 Bot
    expect(bot?.isMain).toBe(true)
  })

  test('skills / mcp 是全局注册表 + id 引用', () => {
    const storage = new Memory()
    const skills = [{ id: 's1', name: 'deploy', description: '发布', instructions: '先跑测试。' }]
    const mcps = [{
      id: 'm1', name: 'fs', transport: 'stdio' as const, command: 'npx', args: ['-y', 'server'],
      env: { A: '1' }, cwd: '', url: '', headers: {}, enabled: true,
    }]
    storage.setItem(SKILLS_KEY, JSON.stringify(skills))
    storage.setItem(MCPS_KEY, JSON.stringify(mcps))
    const bot = createBot({ name: 'Ops', skills: ['s1'], mcp: ['m1'] })
    saveBots([bot], storage)
    const reg = { skills: loadSkills(storage), mcps: loadMcps(storage) }
    const loaded = loadBots(storage, reg)[0]
    expect(loaded?.skills).toEqual(['s1'])
    expect(skillsForBot(loaded ?? bot, loadSkills(storage))[0]?.name).toBe('deploy')
    expect(mcpsForBot(loaded ?? bot, loadMcps(storage))[0]?.command).toBe('npx')
    // 引用不存在的 id → 过滤掉
    const bot2 = createBot({ name: 'X', skills: ['ghost'] })
    expect(skillsForBot(bot2, skills)).toEqual([])
  })

  test('旧格式（内联 skills/mcp）迁移进全局注册表', () => {
    const storage = new Memory()
    storage.setItem(BOTS_KEY, JSON.stringify([{
      id: 'legacy', name: 'Old', skills: [
        { id: 's1', name: 'deploy', description: '发布', instructions: '先跑测试。' },
        { name: 'no-instructions', instructions: '  ' },
      ],
      mcp: [{ id: 'm1', name: 'fs', transport: 'stdio', command: 'npx', args: [], env: {}, cwd: '', url: '', headers: {}, enabled: true }],
    }]))
    const registry: SkillRegistry = { skills: [], mcps: [] }
    const bot = loadBots(storage, registry)[0]
    expect(bot?.skills).toHaveLength(1)
    expect(registry.skills[0]?.name).toBe('deploy')
    expect(registry.mcps[0]?.name).toBe('fs')
    // 同名定义复用，不重复迁移
    const again = loadBots(storage, registry)[0]
    expect(registry.skills).toHaveLength(1)
    expect(again?.skills[0]).toBe(registry.skills[0]?.id)
  })
})
