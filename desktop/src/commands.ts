/** 斜杠命令：补全列表 + 执行（UI 只负责弹层与焦点）。目前只保留 /compact。 */
import { compactContext } from './state'

export type SlashCommand = {
  name: string
  desc: string
  /** 带参数提示；空字符串表示无参数 */
  arg?: string
}

export const COMMANDS: SlashCommand[] = [
  { name: '/compact', desc: '压缩当前会话上下文（摘要替换历史，不可逆）' },
]

export function filterCommands(input: string): SlashCommand[] {
  if (!input.startsWith('/') || input.includes('\n')) return []
  const head = input.split(/\s+/, 1)[0] ?? ''
  if (input.includes(' ') && !COMMANDS.some((c) => c.name === head)) return []
  const q = head.toLowerCase()
  return COMMANDS.filter((c) => c.name.startsWith(q)).slice(0, 8)
}

/** 执行一条斜杠命令；不是已知命令返回 false（调用方按普通消息发送）。 */
export function runCommand(raw: string): boolean {
  const trimmed = raw.trim()
  if (!trimmed.startsWith('/')) return false
  const [head = '', ...rest] = trimmed.split(/\s+/)
  if (head.toLowerCase() !== '/compact') return false
  if (rest.length) return false   // /compact 不带参数；带参数按普通消息交给模型
  void compactContext()
  return true
}
