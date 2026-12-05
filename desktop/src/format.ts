/** 纯格式化助手（无 DOM），组件与测试共用。 */

export function fmtK(n: number): string {
  if (!Number.isFinite(n)) return '0'
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1).replace(/\.0$/, '')}m`
  if (n >= 1000) return `${(n / 1000).toFixed(1).replace(/\.0$/, '')}k`
  return String(Math.round(n))
}

export function fmtTime(ts: number): string {
  const d = new Date(ts)
  const now = new Date()
  const sameDay = d.toDateString() === now.toDateString()
  if (sameDay) return d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
  return d.toLocaleDateString('zh-CN', { month: 'numeric', day: 'numeric' })
}

export function ctxPercent(input: number, max: number): number | null {
  if (!max || max <= 0) return null
  return Math.min(100, Math.round((input / max) * 100))
}

/** 工具参数摘要：优先 path/file/command，否则第一个短字符串值。 */
export function summarizeParams(params?: Record<string, unknown>): string {
  if (!params) return ''
  for (const key of ['path', 'file', 'filename', 'command', 'query', 'url', 'text']) {
    const v = params[key]
    if (typeof v === 'string' && v.trim()) return v.trim()
  }
  for (const v of Object.values(params)) {
    if (typeof v === 'string' && v.trim()) return v.trim()
  }
  const json = JSON.stringify(params)
  return json === '{}' ? '' : json
}

export function truncate(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max)}…` : text
}
