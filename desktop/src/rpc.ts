/**
 * 桌面端的 JSON-RPC 客户端（WebSocket）。
 *
 * 与 `backend/` 共用同一份 WebSocket JSON-RPC 协议，但不依赖任何终端渲染：
 * 事件直接回调给当前轮，连接状态单独上报。协议 SSOT 在 backend/rpc_protocol.py。
 */
import type {
  BootPayload,
  ChatHandlers,
  ConfigView,
  RawImage,
  ThinkingInfo,
  ThemeCatalog,
  ToolCall,
  ToolStatus,
  Usage,
} from './types'

type RpcEvent = {
  type?: string
  text?: string
  id?: string
  name?: string
  arg?: string
  params?: Record<string, unknown>
  line?: string
  status?: ToolStatus
}

type Pending = { resolve: (value: unknown) => void; reject: (err: Error) => void }

const CONNECT_TIMEOUT_MS = 6000

export class RpcError extends Error {
  code?: number
  constructor(message: string, code?: number) {
    super(message)
    this.name = 'RpcError'
    this.code = code
  }
}

export class RpcClient {
  readonly url: string
  onStatus?: (state: 'connecting' | 'online' | 'offline') => void

  private ws: WebSocket | null = null
  private connecting: Promise<WebSocket> | null = null
  private nextId = 1
  private pending = new Map<number, Pending>()
  private handlers: ChatHandlers | null = null
  private tools = new Map<string, ToolCall>()

  constructor(url = 'ws://127.0.0.1:8765') {
    this.url = url
  }

  get connected(): boolean {
    return this.ws?.readyState === WebSocket.OPEN
  }

  connect(): Promise<void> {
    return this.ensure().then(() => undefined)
  }

  close(): void {
    this.ws?.close()
    this.ws = null
  }

  private ensure(): Promise<WebSocket> {
    if (this.ws?.readyState === WebSocket.OPEN) return Promise.resolve(this.ws)
    if (this.connecting) return this.connecting
    this.onStatus?.('connecting')
    this.connecting = new Promise<WebSocket>((resolve, reject) => {
      let sock: WebSocket
      try {
        sock = new WebSocket(this.url)
      } catch (err) {
        reject(err instanceof Error ? err : new Error(String(err)))
        return
      }
      const timer = window.setTimeout(() => {
        try {
          sock.close()
        } catch {
          /* already closed */
        }
        reject(new RpcError(`连接超时（${CONNECT_TIMEOUT_MS}ms）：${this.url}`))
      }, CONNECT_TIMEOUT_MS)

      sock.onopen = () => {
        window.clearTimeout(timer)
        this.ws = sock
        this.onStatus?.('online')
        resolve(sock)
      }
      sock.onmessage = (msg: MessageEvent) => this.handle(String(msg.data))
      sock.onerror = () => {
        window.clearTimeout(timer)
        reject(new RpcError(`无法连接 ${this.url}（后端起了吗？）`))
      }
      sock.onclose = () => {
        window.clearTimeout(timer)
        if (this.ws === sock) {
          this.ws = null
          this.onStatus?.('offline')
        }
        for (const [id, waiter] of this.pending) {
          this.pending.delete(id)
          waiter.reject(new RpcError('连接已关闭'))
        }
        reject(new RpcError('连接已关闭'))
      }
    }).finally(() => {
      this.connecting = null
    })
    // 避免未处理的 rejection 噪音；调用方 await 时仍会拿到错误
    this.connecting.catch(() => {})
    return this.connecting
  }

  private handle(raw: string): void {
    let msg: {
      id?: number
      method?: string
      params?: { event?: RpcEvent }
      result?: unknown
      error?: { code?: number; message?: string }
    }
    try {
      msg = JSON.parse(raw)
    } catch {
      return
    }
    if (msg.method === 'agent/event') {
      const event = msg.params?.event
      if (event) this.dispatch(event)
      return
    }
    if (msg.id === undefined) return
    const waiter = this.pending.get(msg.id)
    if (!waiter) return
    this.pending.delete(msg.id)
    if (msg.error) {
      waiter.reject(new RpcError(msg.error.message ?? 'RPC 错误', msg.error.code))
    } else {
      waiter.resolve(msg.result)
    }
  }

  private dispatch(ev: RpcEvent): void {
    const h = this.handlers
    if (!h) return
    switch (ev.type) {
      case 'answer_delta':
        if (ev.text) h.answerDelta(ev.text)
        break
      case 'thinking_delta':
        if (ev.text) h.thinkingDelta(ev.text)
        break
      case 'thinking_end':
        h.thinkingEnd()
        break
      case 'tool_start': {
        const id = ev.id ?? `tool-${this.tools.size}`
        const tool: ToolCall = {
          id,
          name: ev.name ?? 'tool',
          arg: ev.arg ?? '',
          params: ev.params,
          output: '',
          status: 'running',
        }
        this.tools.set(id, tool)
        h.toolStart(tool)
        break
      }
      case 'tool_line':
        // 协议字段是 text（后端 turn.py 的 tool_line 事件），不是 line
        if (ev.id && ev.text !== undefined) h.toolLine(ev.id, ev.text)
        break
      case 'tool_end':
        if (ev.id) h.toolEnd(ev.id, ev.status ?? 'ok')
        break
      default:
        break
    }
  }

  private call<T>(method: string, params?: Record<string, unknown>): Promise<T> {
    return this.ensure().then((sock) => {
      const id = this.nextId++
      const promise = new Promise<T>((resolve, reject) => {
        this.pending.set(id, { resolve: resolve as (v: unknown) => void, reject })
      })
      sock.send(JSON.stringify({ jsonrpc: '2.0', id, method, params: params ?? {} }))
      return promise
    })
  }

  async boot(): Promise<{ model: string; provider: string; config: ConfigView; theme: ThemeCatalog }> {
    const init = await this.call<{ model?: string; provider?: string }>('initialize')
    const [boot, theme] = await Promise.all([
      this.call<BootPayload>('config/get'),
      this.call<ThemeCatalog>('theme/list').catch(() => null),
    ])
    return {
      model: init.model ?? boot.config.default_model,
      provider: init.provider ?? '',
      config: boot.config,
      theme: theme ?? {
        current: 'dark',
        requested: 'dark',
        base: 'dark',
        colors: {},
        themes: [],
      },
    }
  }

  async chat(args: {
    session: string
    prompt: string
    images?: RawImage[]
    handlers: ChatHandlers
  }): Promise<{ usage?: Usage | null }> {
    const sock = await this.ensure()
    this.handlers = args.handlers
    this.tools = new Map()
    const id = this.nextId++
    const done = new Promise<{ usage?: Usage | null }>((resolve, reject) => {
      this.pending.set(id, { resolve: resolve as (v: unknown) => void, reject })
    })
    const params: Record<string, unknown> = { session: args.session, prompt: args.prompt }
    if (args.images?.length) params.images = args.images
    sock.send(JSON.stringify({ jsonrpc: '2.0', id, method: 'agent/chat', params }))
    try {
      return await done
    } finally {
      this.handlers = null
      this.tools = new Map()
    }
  }

  async cancel(session: string): Promise<void> {
    try {
      await this.call('agent/cancel', { session })
    } catch {
      /* 连接断了就不用取消了 */
    }
  }

  /** 给会话下发 Bot 配置：角色指令 + 内联 Skills + MCP servers。 */
  async configure(
    session: string,
    instructions: string,
    skills: Array<{ name: string; description: string; instructions: string }> = [],
    mcpServers: Record<string, Record<string, unknown>> = {},
  ): Promise<void> {
    await this.call('session/configure', {
      session,
      instructions,
      skills,
      mcp_servers: mcpServers,
    })
  }

  async getThinking(): Promise<ThinkingInfo> {
    return this.call<ThinkingInfo>('thinking/get')
  }

  async setThinking(effort: string): Promise<string> {
    const r = await this.call<{ effort?: string }>('thinking/set', { effort })
    return r.effort ?? effort
  }

  async setModel(model: string): Promise<string> {
    const r = await this.call<{ model?: string }>('model/set', { model })
    return r.model ?? model
  }

  async themeList(): Promise<ThemeCatalog> {
    return this.call<ThemeCatalog>('theme/list')
  }

  async setTheme(name: string): Promise<ThemeCatalog> {
    return this.call<ThemeCatalog>('theme/set', { name })
  }

  async reset(session: string): Promise<void> {
    await this.call('agent/reset', { session })
  }

  /** 压缩会话上下文：后端摘要替换历史并覆盖磁盘快照（不可逆）。 */
  async compact(
    session: string,
  ): Promise<{ compacted: boolean; message?: string; before?: number; after?: number }> {
    return this.call('agent/compact', { session })
  }
}
