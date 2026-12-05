"""WorkspaceSandbox：文件边界仍然收紧，shell/代码执行默认落在工作区。"""
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from sandbox import WorkspaceSandbox


def test_文件读写锁在工作区(tmp_path: Path) -> None:
    sandbox = WorkspaceSandbox(tmp_path)
    asyncio.run(sandbox.write_file("a/b.txt", b"hello"))
    assert asyncio.run(sandbox.read_file("a/b.txt")) == b"hello"
    with pytest.raises(PermissionError, match="越出工作区"):
        asyncio.run(sandbox.read_file(str(tmp_path.parent / "outside.txt")))


def test_shell_默认在工作区执行(tmp_path: Path) -> None:
    sandbox = WorkspaceSandbox(tmp_path)
    result = asyncio.run(sandbox.execute("echo hello-tools"))
    assert result.exit_code == 0
    assert "hello-tools" in result.stdout


def test_shell_拒绝把cwd指到工作区外(tmp_path: Path) -> None:
    sandbox = WorkspaceSandbox(tmp_path)
    with pytest.raises(PermissionError, match="越出工作区"):
        asyncio.run(sandbox.execute("echo nope", cwd=str(tmp_path.parent)))