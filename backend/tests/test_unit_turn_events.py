"""流事件映射离线单测 —— 用实跑抓到的真实 Strands 事件形状驱动 EventMapper。

真模型套件要后端 + 上游端点，这里把「chunk → 协议事件」的等价关系钉死：
正文/思考增量、工具参数拼装、工具结果、零参数工具补 tool_start、usage 映射与文本兜底。
"""
from __future__ import annotations

from types import SimpleNamespace

import turn

# 实跑探针里真实出现过的形状；多余键（agent/messages/...）原样保留
TEXT = {"data": "完成", "delta": {"text": "完成"}, "agent": object(), "messages": []}
REASONING = {"reasoningText": "先想", "delta": {"reasoningContent": {"text": "先想"}}, "reasoning": True}
TOOL_DELTA = {"type": "tool_use_stream", "delta": {"toolUse": {"input": '{"text": "hi"}'}},
              "current_tool_use": {"toolUseId": "c1", "name": "probe_echo", "input": '{"text": "hi"}'}}
TOOL_DELTA_PARTIAL = {"type": "tool_use_stream",
                      "current_tool_use": {"toolUseId": "c1", "name": "probe_echo", "input": '{"text": "h'}}
ASSISTANT_TOOL = {"message": {"role": "assistant", "content": [
    {"toolUse": {"toolUseId": "c1", "name": "probe_echo", "input": {"text": "hi"}}}]}}
TOOL_RESULT = {"message": {"role": "user", "content": [{"toolResult": {
    "toolUseId": "c1", "status": "success", "content": [{"text": "echo:hi"}]}}]}}


class _Result:
    def __init__(self, text: str, usage: dict) -> None:
        self._text = text
        self.metrics = SimpleNamespace(agent_invocations=[SimpleNamespace(usage=usage)])

    def __str__(self) -> str:
        return self._text + "\n"


def test_正文与思考增量():
    m = turn.EventMapper()
    assert m.feed(TEXT) == [{"type": "answer_delta", "text": "完成"}]
    assert m.feed(REASONING) == [{"type": "thinking_delta", "text": "先想"}]
    assert m.text == "完成"


def test_工具参数拼完才发tool_start且只发一次():
    m = turn.EventMapper()
    assert m.feed(TOOL_DELTA_PARTIAL) == [], "半截 JSON 不发 tool_start"
    events = m.feed(TOOL_DELTA)
    assert events == [{"type": "tool_start", "id": "c1", "name": "probe_echo",
                       "arg": "probe_echo hi", "params": {"text": "hi"}}], events
    assert m.feed(ASSISTANT_TOOL) == [{"type": "thinking_end"}], "已发过的不重复，assistant 消息收尾思考"


def test_工具结果映射成line与end():
    m = turn.EventMapper()
    m.feed(TOOL_DELTA)
    events = m.feed(TOOL_RESULT)
    assert events[0] == {"type": "tool_line", "id": "c1", "text": "echo:hi"}, events
    assert events[1] == {"type": "tool_end", "id": "c1", "status": "ok"}, events


def test_零参数工具从assistant消息补tool_start():
    m = turn.EventMapper()
    message = {"message": {"role": "assistant", "content": [
        {"toolUse": {"toolUseId": "c9", "name": "no_args", "input": {}}}]}}
    events = m.feed(message)
    assert events[0]["type"] == "tool_start" and events[0]["params"] == {}, events
    assert events[-1] == {"type": "thinking_end"}


def test_结果usage映射与文本兜底():
    m = turn.EventMapper()
    m.feed(TEXT)
    m.feed({"result": _Result("兜底文本", {"inputTokens": 10, "outputTokens": 5, "totalTokens": 15,
                                          "cacheReadInputTokens": 8, "cacheWriteInputTokens": 2})})
    assert m.usage == {
        "input_token_count": 10, "output_token_count": 5, "total_token_count": 15,
        "cache_read_input_token_count": 8, "cache_creation_input_token_count": 2}, m.usage
    assert m.text == "完成", "有增量时用增量，不被 result 文本覆盖"


def test_没有增量时用result文本():
    m = turn.EventMapper()
    m.feed({"result": _Result("只有兜底", {"inputTokens": 0, "outputTokens": 0, "totalTokens": 0})})
    assert m.text == "只有兜底"
    assert m.usage is None, "全零 usage → None（前端退回本地估算）"
