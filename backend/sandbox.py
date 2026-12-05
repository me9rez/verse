"""工作区沙箱 —— agent 的文件工具只能碰 WORKSPACE 里的路径。

上一版是 Agent Framework 的 FileSystemAgentFileStore（自带 `..`/绝对路径逃逸与符号链接拒绝）。
换到 Strands 后文件工具统一走 `agent.sandbox`，默认的 NotASandboxLocalEnvironment 直接操作
宿主机、且允许任意绝对路径——按本仓库「工具锁在 workspace」的既有边界，这里补一个最小实现：
每次路径解析先 resolve()（顺带解开符号链接），再要求结果落在 root 之内。

只实现文件读写与目录列举；命令执行一律拒绝（shell 工具没有装配，execute 不应该被调用）。
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from strands.sandbox import FileInfo, Sandbox


class WorkspaceSandbox(Sandbox):
    """把文件操作限制在 root 目录内的本地沙箱（root 已在 bootstrap.init 里 resolve）。"""

    def __init__(self, root: Path) -> None:
        self.root = Path(root).resolve()

    def _resolve(self, path: str) -> Path:
        p = Path(path)
        candidate = p if p.is_absolute() else self.root / p
        resolved = candidate.resolve()
        if resolved != self.root and self.root not in resolved.parents:
            raise PermissionError(f"路径越出工作区：{path}")
        return resolved

    async def read_file(self, path: str, **kwargs: Any) -> bytes:
        return await asyncio.to_thread(self._resolve(path).read_bytes)

    async def write_file(self, path: str, content: bytes, **kwargs: Any) -> None:
        target = self._resolve(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(target.write_bytes, content)

    async def remove_file(self, path: str, **kwargs: Any) -> None:
        await asyncio.to_thread(self._resolve(path).unlink)

    async def list_files(self, path: str, **kwargs: Any) -> list[FileInfo]:
        target = self._resolve(path)
        entries: list[FileInfo] = []
        for child in sorted(target.iterdir()):
            is_dir = child.is_dir()
            entries.append(FileInfo(
                name=child.name,
                is_dir=is_dir,
                size=None if is_dir else child.stat().st_size,
            ))
        return entries

    async def execute_streaming(self, command: str, *, timeout: float | None = None,
                                cwd: str | None = None, env: dict[str, str] | None = None,
                                **kwargs: Any):
        """不提供命令执行（未装配 shell 工具）。显式拒绝，避免静默落到宿主机。"""
        raise PermissionError("工作区沙箱不提供命令执行")
        yield  # pragma: no cover —— 让函数保持 async generator 形状

    async def execute_code_streaming(self, code: str, language: str, *,
                                     timeout: float | None = None, cwd: str | None = None,
                                     env: dict[str, str] | None = None, **kwargs: Any):
        raise PermissionError("工作区沙箱不提供代码执行")
        yield  # pragma: no cover
