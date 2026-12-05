"""工作区沙箱 —— 文件工具只能碰 WORKSPACE，命令默认在 WORKSPACE 里跑。

上一版是 Agent Framework 的 FileSystemAgentFileStore（自带 `..`/绝对路径逃逸与符号链接拒绝）。
换到 Strands 后文件工具统一走 `agent.sandbox`，默认的 NotASandboxLocalEnvironment 直接操作
宿主机、且允许任意绝对路径——文件操作仍按本仓库边界收紧：每次路径解析先 resolve()（顺带解开
符号链接），再要求结果落在 root 之内。

bot 现在开放 harness 全部工具，shell / programmatic_tool_caller 需要命令与代码执行能力：
默认 cwd 固定为 WORKSPACE，但**不是操作系统级隔离**，命令仍以当前用户权限运行。文件读写/删除/
列举继续锁在 WORKSPACE；命令里显式 `cd ..` 无法被这个类拦住，这是开放 shell 的代价。
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from strands.sandbox import FileInfo, Sandbox
from strands.sandbox.not_a_sandbox_local_environment import NotASandboxLocalEnvironment


class WorkspaceSandbox(Sandbox):
    """把文件操作限制在 root 目录内的本地沙箱（root 已在 bootstrap.init 里 resolve）。"""

    def __init__(self, root: Path) -> None:
        self.root = Path(root).resolve()
        # 命令/代码执行交给 Strands 的宿主实现（Windows 上走 PowerShell），
        # cwd 由下面两个方法收敛到工作区；文件操作仍用本类的 _resolve 边界。
        self._host = NotASandboxLocalEnvironment()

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
        """在工作区里执行命令（默认 cwd=WORKSPACE，宿主权限，无 OS 级隔离）。"""
        target = str(self._resolve(cwd)) if cwd else str(self.root)
        async for chunk in self._host.execute_streaming(
            command, timeout=timeout, cwd=target, env=env, **kwargs
        ):
            yield chunk

    async def execute_code_streaming(self, code: str, language: str, *,
                                     timeout: float | None = None, cwd: str | None = None,
                                     env: dict[str, str] | None = None, **kwargs: Any):
        """用 language 解释器执行代码（cwd 同样默认工作区）。"""
        target = str(self._resolve(cwd)) if cwd else str(self.root)
        async for chunk in self._host.execute_code_streaming(
            code, language, timeout=timeout, cwd=target, env=env, **kwargs
        ):
            yield chunk
