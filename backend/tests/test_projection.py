"""投影纯函数测试：确定性占位符 + 事实源只读（离线，无进程/文件副作用）。

对应 .hermes/plans/2026-09-26_115438-image-projection.md 的核心保证：
同一图片在任何请求里投影出逐字节相同的文本（前缀缓存不变）；存储消息永不改动。
"""
from __future__ import annotations

import base64
from typing import Any, cast

import projection as P

PNG_1X1 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
PNG_URI = f"data:image/png;base64,{PNG_1X1}"
PNG_BLOCK = {"image": {"format": "png", "source": {"bytes": base64.b64decode(PNG_1X1)}}}


def test_占位符确定性():
    """同一 uri 两次投影逐字节相同；不同图占位符不同；占位符含媒体类型与大小线索。"""
    a = P.image_placeholder(PNG_URI)
    b = P.image_placeholder(PNG_URI)
    assert a == b, (a, b)
    assert "image/png" in a and "sha256:" in a, a
    assert P.image_placeholder(PNG_URI + "AAAA") != a, "不同图片必须得到不同占位符"


def test_内容块投影_位置保持与非图片项不动():
    text_a = {"text": "看图"}
    text_b = {"text": "回答两个字"}
    content = [text_a, PNG_BLOCK, text_b]
    out = P.project_content(content, True)
    assert len(out) == 3, out
    assert out[0] is text_a and out[2] is text_b, "非图片块必须引用原对象"
    assert "image" not in out[1] and "sha256:" in out[1]["text"], out[1]
    assert "data:" not in out[1]["text"], "占位符里不得残留 base64 载荷"
    assert "image" in content[1], "入参（事实源）不得被改动"


def test_内容块投影_无图与恒等路径():
    content = [{"text": "纯文本"}]
    assert P.project_content(content, True) is content, "无图内容原序列复用"
    assert P.project_content([PNG_BLOCK], False)[0] is PNG_BLOCK, "恒等路径原对象放行"


def test_消息投影_含图消息新建且事实源只读():
    msg: Any = {"role": "user", "content": [{"text": "看图"}, PNG_BLOCK]}
    out = P.project_messages([msg], project=True)
    assert len(out) == 1 and out[0] is not msg, "含图消息必须新建，不原地改"
    assert msg["content"][1] is PNG_BLOCK, "事实源里的图片块原样保留"
    projected = cast(dict[str, Any], out[0]["content"][1])
    assert projected["text"].startswith("[图片已省略 image/png"), projected
    assert out[0]["content"][0] is msg["content"][0], "非图片内容项引用原对象"


def test_消息投影_无图消息与恒等路径():
    plain: Any = {"role": "user", "content": [{"text": "hi"}]}
    assert P.project_messages([plain], True)[0] is plain, "无图消息复用原对象"
    assert P.project_messages([plain], False)[0] is plain, "恒等路径原对象放行"


def test_模型请求钩子只改请求视图():
    """ProjectedOpenAIModel 真的把请求里的图片换成占位符，历史消息不动。"""
    model = P.ProjectedOpenAIModel(project_images=True, model_id="probe",
                                   client_args={"api_key": "k", "base_url": "http://127.0.0.1:1/v1"})
    msg: Any = {"role": "user", "content": [{"text": "看图"}, PNG_BLOCK]}
    request = model.format_request([msg], tool_specs=[])
    parts = request["messages"][0]["content"]
    assert all(part["type"] != "image_url" for part in parts), parts
    assert "sha256:" in parts[1]["text"], parts[1]
    assert msg["content"][1] is PNG_BLOCK, "请求投影之后事实源仍是图片块"
