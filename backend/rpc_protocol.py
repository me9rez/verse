"""Verse Agent Backend 的协议层 —— JSON-RPC 2.0 over WebSocket（本模块 docstring 是协议 SSOT）。

信封构造、错误码、每连接发送口（Conn）都收在这个域里；方法实现按协议域分在
methods_*.py（分发表在 dispatch.py），传输循环在 server.py，配置见 config.py。

════════════════════════════════════════════════════════════════
JSON-RPC 2.0 over WebSocket 协议
════════════════════════════════════════════════════════════════
客户端 → 服务端（请求，带 id）：
  {"jsonrpc":"2.0","id":1,"method":"agent/chat",
   "params":{"session":"<sid>","prompt":"<用户输入>"}}
      可选 params.images = [{"media_type":"image/png","data":"<base64>"}]：
      多模态输入（≤4 张、单图 base64 ≤12MB）。会话存储的是原始图片（唯一事实源）；
      当前模型 capabilities 未声明 image_in 时，请求发出前把图片投影为确定性文本占位符
      （projection.py，逐字节稳定以保前缀缓存），result 附 images_omitted=N。
      图片经 Strands 内容块（{"image": {"format", "source": {"bytes"}}}）与文本合成一条 user 消息进 harness。
  {"jsonrpc":"2.0","id":9,"method":"agent/cancel","params":{"session":"<sid>"}}
      → 应答 {"result":{"cancelled":true|false}}；被取消那轮的 chat 请求另收 -32001 终态
  {"jsonrpc":"2.0","id":2,"method":"agent/reset","params":{"session":"<sid>"}}
  {"jsonrpc":"2.0","id":15,"method":"agent/compact","params":{"session":"<sid>"}}
      → 应答 {"result":{"compacted":true,"before":N,"after":M}}；
        历史太短（< compact.MIN_MESSAGES）时 {"compacted":false,"message":...}，不算失败。
      → 语义：压缩会话上下文——用该会话的同一模型把历史总结成一段摘要，
        消息历史整体替换为一条带摘要的 user 消息，磁盘快照整体覆盖（原始消息丢弃，不可逆）。
        有轮次在跑时拒绝（-32003）。前端唯一入口是斜杠命令 /compact。
  {"jsonrpc":"2.0","id":7,"method":"model/set","params":{"model":"<模型 id>"}}
      → 应答 {"result":{"model":"<新 id>","provider":...,"rebuilt":true}}
      → 语义：切服务端默认模型 = 校验新模型 + 丢弃内存里的会话 Agent（全局生效，
        影响后续所有轮次；下次访问按新模型重建，磁盘历史不受影响）。
        有轮次在跑时拒绝（-32003）；空 model → -32602。
        initialize.result.model 是当前 model 的权威回显，客户端据此显示。
  {"jsonrpc":"2.0","id":4,"method":"config/get"}
      → {"result":{"config":<脱敏视图>,"sources":[实际读到的 toml 绝对路径]}}
      → config.providers[].api_key 恒为 "***set***"|"",明文永不下发；
        gateway.workspace/history 为服务端解析后的绝对路径。
        config.thinking.effort = 当前思考档位（运行时状态，非 toml 配置，见 thinking/set）。
  {"jsonrpc":"2.0","id":10,"method":"thinking/get"}
      → 应答 {"result":{"effort":"low|medium|high|xhigh|max|off|", "model":"<当前模型>",
             "support_efforts":[...], "default_effort":..., "off_effort":..., "capabilities":[...]}}
      → support_efforts 为空（模型没配）时回默认档位表 low/medium/high/xhigh。
  {"jsonrpc":"2.0","id":11,"method":"thinking/set","params":{"effort":"<档位>"}}
      → 应答 {"result":{"effort":"<生效档位>"}}；空参数/不在 support_efforts → -32602。
      → 语义：思考强度（Kimi [models.*].support_efforts/default_effort/off_effort），全局状态，
        下一轮 chat 生效；与 model/set 不同——不重建 harness，会话历史与 Agent 不受影响。
        "off" 映射到模型的 off_effort（没配则发端点通用的 "none"）；EFFORT 空 = 不发思考参数。
  {"jsonrpc":"2.0","id":14,"method":"session/configure","params":{
     "session":"<sid>","instructions":"<角色指令>",
     "skills":[{"name":"<kebab-case>","description":"<一句话>","instructions":"<markdown>"}],
     "mcp_servers":{"<name>":{"command":"<stdio 命令>","args":[...],"env":{...}}
                             | {"url":"<http(s) URL>","headers":{...}}}}}
      → 应答 {"result":{"session","configured":bool,"changed":bool,"length":int,
                         "skills":int,"mcp_servers":int}}
      → 语义：给该会话配置 Bot（桌面端「Bot 人物设定」）。instructions 只追加在固定领域指令之后，
        不覆盖工作区边界/语言规则（≤4000 字）；skills 是内联 Agent Skill（name 必须 kebab-case，
        description ≤800、instructions ≤20000，最多 20 个）；mcp_servers 是标准 mcpServers 配置
        （stdio 的 command/args/env/cwd 或 HTTP 的 url/headers，最多 20 个）。
        非法结构/超长 → -32602；三者都空 = 清空。有变化时丢弃该会话内存 Agent 并 shutdown
        （MCP 子进程跟着收掉），下一轮按新配置重建；磁盘历史不受影响。
  {"jsonrpc":"2.0","id":12,"method":"theme/list"}
      → 应答 {"result":{"current":"<生效主题名>","requested":"<配置里写的主题名>",
             "base":"dark"|"light","colors":{<19 个 token → "#rrggbb">},
             "themes":[{"name","displayName","base","colors","source":"builtin"|"custom","path"?}]}}
      → 主题文件由后端读（前端不读配置文件与业务环境变量）：扫 <VERSE_HOME>/themes/*.json，
        每次调用重扫目录（新加的主题文件不用重启）；内置 dark/light 恒在（source="builtin"）。
        自定义主题 schema 与 Kimi Code 相同：
          {"name":"ember","displayName"?,"base"?:"dark"|"light","colors":{"<token>":"#rrggbb"}}
        未写的 token 回退 base 调色板；非法色值/未知 token 静默跳过；坏文件只跳过它自己。
        桌面端把主题选择存在 localStorage，不由后端持久化。
  {"jsonrpc":"2.0","id":13,"method":"theme/set","params":{"name":"<主题名>"}}
      → 应答 {"result":{"name":"<生效名>","base":"dark"|"light","colors":{<19 个 token>}}}
      → 语义：**会话内**切换，不写配置文件；
        没找到对应主题文件时按内置名处理，完全认不出 → -32602。
        前端拿到 colors 后重建 palette 并把转写区全量重绘（行样式是渲染时求值的，见 rows.ts）。
  {"jsonrpc":"2.0","id":3,"method":"initialize"} / {"method":"ping"}

服务端 → 客户端（一轮进行中的流式事件，通知，无 id）：
  {"jsonrpc":"2.0","method":"agent/event",
   "params":{"session":"<sid>","event":<Event>}}

  Event := {"type":"thinking_delta","text":str}            ← chunk 的 text_reasoning
         | {"type":"thinking_end"}                         ← 一次模型调用结束
         | {"type":"tool_start","id","name","arg","params"} ← arguments 已拼完整并解析
         | {"type":"tool_line","id","text"}                 ← 工具执行输出（截断 4000）
         | {"type":"tool_end","id","status":"ok"|"error"}
         | {"type":"answer_delta","text":str}               ← chunk 的 text 增量

一轮的终态（有 id，恰好一个）：
  成功 {"jsonrpc":"2.0","id":1,"result":{"ok":true,"text":<全文>,"usage":{...}}}
  失败 {"jsonrpc":"2.0","id":1,"error":{"code":...,"message":...}}

  错误码：-32700 解析错误 / -32600 非法请求 / -32601 方法不存在
         -32602 参数非法 / -32000 模型调用失败 / -32001 已取消
         -32003 该会话上一轮还在跑

流式模式 = 「事件通知在前、终态响应在后」：JSON-RPC 规范无流式语义，
客户端按请求 id 把事件归到当前轮，终态到达即该轮结束。
════════════════════════════════════════════════════════════════

配置（唯一来源 = TOML 文件，实现见 config.py；没有任何业务环境变量）：
  $VERSE_HOME/config.toml    默认 ~/.verse/config.toml   providers/models/gateway/默认值
  <repo>/.verse/local.toml   项目级覆盖（标量替换、表递归深合并）
  唯一环境变量 VERSE_HOME = 换配置目录，不参与业务配置。坏文件 = 警告+回退默认，不中断启动。
  密钥：providers.<name>.api_key 明文存文件；config/get 只下发 "***set***"|"",明文永不外传。
"""
from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any

# 错误码常量：值即上面 docstring 里那张表（前端按码分流，test_unit_protocol 守值）
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
RUN_FAILED = -32000
CANCELLED = -32001
SESSION_BUSY = -32003

# 服务端身份：initialize.result 回显，客户端据此判断服务端版本（协议只加不改）
SERVER_NAME = "verse-agent-backend"
SERVER_VERSION = "1.0.0"

# initialize.result.methods 的能力发现清单；必须等于 dispatch.HANDLERS 的键集合
# （test_unit_protocol 守着这条不变量——清单撒谎会让客户端误判服务端能力）
METHODS = ["initialize", "ping", "agent/chat", "agent/cancel", "agent/reset", "agent/compact",
           "model/set", "thinking/get", "thinking/set",
           "session/configure",
           "theme/list", "theme/set", "config/get"]


def event(session: str, ev: dict[str, Any]) -> dict[str, Any]:
    """agent/event 通知信封（无 id）：客户端按请求 id 把它归到当前轮。"""
    return {"jsonrpc": "2.0", "method": "agent/event",
            "params": {"session": session, "event": ev}}


def err(rid: Any, code: int, message: str) -> dict[str, Any]:
    """错误终态信封；一轮恰好一个终态（result 或 error），两者都走 Conn。"""
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


@dataclass
class Conn:
    """一条连接的状态与串行发送口 —— 原 handler 里的局部变量（ws / send_lock / tasks）收成一处。

    事件与终态共用一把锁：帧不会交错损坏（与原来每连接一个 asyncio.Lock 等价）。
    tasks 按 session 索引进行中的轮次，agent/cancel 靠它掐轮、agent/chat 靠它判忙。
    """

    ws: Any
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    tasks: dict[str, asyncio.Task[Any]] = field(default_factory=dict)

    async def send(self, payload: dict[str, Any]) -> None:
        async with self.lock:
            await self.ws.send(json.dumps(payload, ensure_ascii=False))

    async def reply(self, rid: Any, result: dict[str, Any]) -> None:
        await self.send({"jsonrpc": "2.0", "id": rid, "result": result})

    async def fail(self, rid: Any, code: int, message: str) -> None:
        await self.send(err(rid, code, message))

    async def event(self, session: str, ev: dict[str, Any]) -> None:
        await self.send(event(session, ev))
