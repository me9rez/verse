import { describe, expect, test } from 'vitest'
import { ctxPercent, fmtK, summarizeParams, truncate } from '../src/format'

describe('format', () => {
  test('fmtK', () => {
    expect(fmtK(999)).toBe('999')
    expect(fmtK(1200)).toBe('1.2k')
    expect(fmtK(120_000)).toBe('120k')
    expect(fmtK(1_200_000)).toBe('1.2m')
  })

  test('ctxPercent 没有窗口时返回 null', () => {
    expect(ctxPercent(1200, 200_000)).toBe(1)
    expect(ctxPercent(1200, 0)).toBeNull()
    expect(ctxPercent(300_000, 200_000)).toBe(100)
  })

  test('工具参数摘要优先 path，其次第一个字符串', () => {
    expect(summarizeParams({ content: 'x', path: '/tmp/a.ts' })).toBe('/tmp/a.ts')
    expect(summarizeParams({ query: 'hello' })).toBe('hello')
    expect(summarizeParams({ n: 1, b: true })).toBe('{"n":1,"b":true}')
    expect(summarizeParams({})).toBe('')
  })

  test('truncate 加省略号', () => {
    expect(truncate('abcdef', 3)).toBe('abc…')
    expect(truncate('abc', 3)).toBe('abc')
  })
})
