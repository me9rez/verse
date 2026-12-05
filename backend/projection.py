"""图片消息的请求时投影 —— 会话事实源只读，视图按当前模型能力生成。

设计（见 .hermes/plans/2026-09-26_115438-image-projection.md）：
  - Strands 会话快照里的事实（原始图片 bytes）永不改动；
  - 非 image_in 模型在「请求发出前」把图片内容块替换为确定性文本占位符（原位置原顺序）；
  - 占位符 = f(图片内容本身)：sha256 前 8 位 + media_type + 大小，与位置/轮次/会话无关——
    同一张图在任何请求里投影出逐字节相同的文本，同一模型内逐轮追加，上游 prompt cache 命中；
  - image_in 模型走恒等投影：不重建、不重序列化，请求与它自己历史轮次字节一致。

投影点从 Agent Framework 的 message_preparer / _prepare_request 换成了 Strands 模型的
format_request / _format_request：两者都只改「这一次请求的视图」，历史消息仍是原对象。

本模块是纯函数集合（无 config / 文件 / 进程副作用），pytest 可直接 import。
"""
from __future__ import annotations

import base64
import hashlib
from collections.abc import Sequence
from typing import Any

from strands.models.openai import OpenAIModel
from strands.models.openai_responses import OpenAIResponsesModel
from strands.types.content import Message


def image_placeholder(uri: str) -> str:
    """图片 → 确定性文本占位符。

    data URI：从 base64 载荷取哈希与大小；外部 URL：对 URL 本身取哈希。
    同一 uri 永远得到同一文本——这是前缀缓存不失效的根基，禁止加入位置/时间等请求态信息。
    """
    if uri.startswith("data:"):
        head, _, b64 = uri.partition(",")
        media = head[5:].split(";", 1)[0] or "image/unknown"
        digest = hashlib.sha256(b64.encode()).hexdigest()[:8]
        size_kb = max(1, len(b64) * 3 // 4 // 1024)
        return f"[图片已省略 {media} sha256:{digest} {size_kb}KB —— 当前模型不支持图片输入]"
    digest = hashlib.sha256(uri.encode()).hexdigest()[:8]
    return f"[图片已省略 sha256:{digest} —— 当前模型不支持图片输入]"


def _image_block_placeholder(block: dict[str, Any]) -> str:
    """Strands 图片内容块 → 占位符。

    块形如 {"image": {"format": "png", "source": {"bytes": b"..."}}}（远程地址是
    source.location）。bytes 拼回 data URI 后走同一个 image_placeholder，
    保证与旧版按 data URI 投影出的文本逐字节一致。
    """
    image = block.get("image") or {}
    source = image.get("source") or {}
    data = source.get("bytes")
    if isinstance(data, (bytes, bytearray)):
        b64 = base64.b64encode(bytes(data)).decode("ascii")
        fmt = str(image.get("format") or "unknown")
        return image_placeholder(f"data:image/{fmt};base64,{b64}")
    location = source.get("location") or {}
    return image_placeholder(str(location.get("url") or ""))


def project_content(content: Sequence[Any], project: bool) -> Sequence[Any]:
    """消息内容块级投影：图片块 → 文本占位符，原位置原顺序。

    project=False 直接返回原序列（恒等）；有图片时新建列表，非图片块引用原对象。
    """
    if not project:
        return content
    out: list[Any] = []
    changed = False
    for block in content:
        if isinstance(block, dict) and "image" in block:
            out.append({"text": _image_block_placeholder(block)})
            changed = True
        else:
            out.append(block)
    return out if changed else content


def project_messages(messages: Sequence[Message], project: bool) -> list[Message]:
    """消息列表级投影（请求视图）：含图消息新建，无图消息原对象复用。

    入参（会话事实源）只读——绝不原地修改 content 列表或消息字典。
    """
    if not project:
        return list(messages)
    out: list[Message] = []
    for message in messages:
        content = message.get("content") or []
        projected = project_content(content, True)
        out.append(message if projected is content else {**message, "content": list(projected)})
    return out


class ProjectedOpenAIModel(OpenAIModel):
    """Chat Completions 客户端：请求前按能力旗标投影图片（非 image_in 模型用）。"""

    def __init__(self, *, project_images: bool, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._project_images = project_images

    def format_request(
        self,
        messages: Sequence[Message],
        tool_specs: Any = None,
        system_prompt: str | None = None,
        tool_choice: Any = None,
        *,
        system_prompt_content: Any = None,
        agent_metadata: Any = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """覆写官方请求格式化钩子：投影只作用于本次请求，历史消息不被改写。"""
        return super().format_request(
            project_messages(messages, self._project_images),
            tool_specs,
            system_prompt,
            tool_choice,
            system_prompt_content=system_prompt_content,
            agent_metadata=agent_metadata,
            **kwargs,
        )


class ProjectedOpenAIResponsesModel(OpenAIResponsesModel):
    """Responses API 客户端：同上，覆写 `_format_request`（该库没有公开的 format_request 钩子）。"""

    def __init__(self, *, project_images: bool, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._project_images = project_images

    def _format_request(
        self,
        messages: Sequence[Message],
        tool_specs: Any = None,
        system_prompt: str | None = None,
        tool_choice: Any = None,
        model_state: dict[str, Any] | None = None,
        agent_metadata: Any = None,
        *,
        dynamic_trailing_blocks: int = 0,
    ) -> dict[str, Any]:
        return super()._format_request(
            project_messages(messages, self._project_images),
            tool_specs,
            system_prompt,
            tool_choice,
            model_state,
            agent_metadata,
            dynamic_trailing_blocks=dynamic_trailing_blocks,
        )
