"""协议轻量面：握手 / config/get / 错误码 / model 切换（请求 live_server）。"""
from __future__ import annotations

import asyncio

import websockets

from conftest import RPC_URL
from rpc_helpers import Rpc, new_sid


def _run(coro):
    return asyncio.run(coro)


def test_initialize_and_ping(live_server):
    async def inner():
        async with websockets.connect(RPC_URL) as ws:
            rpc = Rpc(ws)
            r = await rpc.call("initialize", timeout=10)
            assert r.get("result", {}).get("server") == "verse-agent-backend", \
                f"initialize — {str(r.get('result') or r.get('error'))[:120]}"
            r = await rpc.call("ping", timeout=10)
            assert r.get("result", {}).get("pong") is True, f"ping — {r.get('result')}"
    _run(inner())


def test_config_get脱敏与结构(live_server):
    async def inner():
        async with websockets.connect(RPC_URL) as ws:
            rpc = Rpc(ws)
            r = await rpc.call("config/get", timeout=10)
            res = r.get("result") or {}
            cfg = res.get("config") or {}
            providers = cfg.get("providers")
            assert isinstance(providers, list) and all(
                p.get("api_key") in ("", "***set***") for p in providers
            ), f"config/get 的 api_key 已脱敏 — {str(r.get('error') or providers)[:120]}"
            assert isinstance(res.get("sources"), list) and all(
                s.endswith(".toml") for s in res["sources"]
            ), f"config/get.sources 是 toml 绝对路径 — {res.get('sources')}"
            assert "tui" not in cfg, "TUI 已删除，config/get 不应再下发 tui 段"
    _run(inner())


def test_thinking档位读写校验与持久(live_server):
    async def inner():
        async with websockets.connect(RPC_URL) as ws:
            rpc = Rpc(ws)
            r = await rpc.call("thinking/get", timeout=10)
            res = r.get("result") or {}
            assert res.get("model"), f"thinking/get 回当前模型 — {res or r.get('error')}"
            assert isinstance(res.get("support_efforts"), list) and res["support_efforts"], \
                f"thinking/get 回支持档位表（模型没配也回默认表） — {res}"
            orig = res.get("effort", "")
            legal = res["support_efforts"][0]
            r = await rpc.call("thinking/set", {"effort": legal}, timeout=10)
            assert r.get("result", {}).get("effort") == legal, \
                f"thinking/set 合法档位回显 — {r.get('result') or r.get('error')}"
            r = await rpc.call("thinking/set", {"effort": "off"}, timeout=10)
            assert r.get("result", {}).get("effort") == "off", \
                f"off 恒合法（下发映射 off_effort/none） — {r.get('result') or r.get('error')}"
            r = await rpc.call("thinking/get", timeout=10)
            assert r.get("result", {}).get("effort") == "off", f"档位跨调用持久 — {r.get('result')}"
            r = await rpc.call("thinking/set", {"effort": "turbo"}, timeout=10)
            assert r.get("error", {}).get("code") == -32602, f"列表外档位 → -32602 — {r.get('error')}"
            r = await rpc.call("thinking/set", {"effort": ""}, timeout=10)
            assert r.get("error", {}).get("code") == -32602, f"空 effort → -32602 — {r.get('error')}"
            r = await rpc.call("config/get", timeout=10)
            assert "thinking" in (r.get("result", {}).get("config") or {}), \
                "config/get 附带 thinking 运行时状态"
            if orig:
                await rpc.call("thinking/set", {"effort": orig}, timeout=10)  # 还原，不污染后续验证
    _run(inner())


def test_images多模态校验(live_server):
    async def inner():
        async with websockets.connect(RPC_URL) as ws:
            rpc = Rpc(ws)
            sid = new_sid("img")
            png1x1 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
            r = await rpc.call("agent/chat", {"session": sid, "prompt": "看图", "images": "no"}, timeout=10)
            assert r.get("error", {}).get("code") == -32602, f"images 非 list → -32602 — {r.get('error')}"
            r = await rpc.call("agent/chat", {"session": sid, "prompt": "看图",
                                              "images": [{"media_type": "text/plain", "data": png1x1}]}, timeout=10)
            assert r.get("error", {}).get("code") == -32602, f"media_type 非 image/* → -32602 — {r.get('error')}"
            r = await rpc.call("agent/chat", {"session": sid, "prompt": "看图",
                                              "images": [{"media_type": "image/png", "data": "!!!bad!!!"}]}, timeout=10)
            assert r.get("error", {}).get("code") == -32602, f"非法 base64 → -32602 — {r.get('error')}"
            r = await rpc.call("agent/chat", {"session": sid, "prompt": "看图",
                                              "images": [{"media_type": "image/png", "data": png1x1}] * 5}, timeout=10)
            assert r.get("error", {}).get("code") == -32602, f"超过 4 张 → -32602 — {r.get('error')}"
            r = await rpc.call("agent/chat", {"session": sid, "prompt": "看图",
                                              "images": [{"media_type": "image/png", "data": ""}]}, timeout=10)
            assert r.get("error", {}).get("code") == -32602, f"空 data → -32602 — {r.get('error')}"
    _run(inner())


def test_错误路径(live_server):
    async def inner():
        async with websockets.connect(RPC_URL) as ws:
            rpc = Rpc(ws)
            sid = new_sid("err")
            r = await rpc.call("no/such/method", timeout=10)
            assert r.get("error", {}).get("code") == -32601, f"method not found → -32601 — {r.get('error')}"
            r = await rpc.call("agent/chat", {"session": sid, "prompt": "   "})
            assert r.get("error", {}).get("code") == -32602, f"坏 prompt → -32602 — {r.get('error')}"
    _run(inner())


def test_model回显切换与恢复(live_server):
    async def inner():
        async with websockets.connect(RPC_URL) as ws:
            rpc = Rpc(ws)
            r = await rpc.call("initialize", timeout=10)
            orig = r.get("result", {}).get("model")
            assert orig, f"initialize 回显当前 model — {orig}"
            try:
                r = await rpc.call("model/set", {"model": "probe-model"})
                res = r.get("result") or {}
                assert res.get("model") == "probe-model" and res.get("rebuilt") is True, \
                    f"model/set 回显新 model — {res or r.get('error')}"
                r = await rpc.call("initialize", timeout=10)
                assert r.get("result", {}).get("model") == "probe-model", \
                    f"initialize 跟随切换后的 model — {r.get('result', {}).get('model')}"
                r = await rpc.call("model/set", {"model": ""})
                assert r.get("error", {}).get("code") == -32602, f"空 model → -32602 — {r.get('error')}"
            finally:
                await rpc.call("model/set", {"model": orig})  # 切回原值，不污染后续手工验证
    _run(inner())
