# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""手写文档里的服务面数字必须与代码现算一致（2026-12 复审 A8 / 阶段 0）。

``docs/generated/`` 是生成制，但 ``ARCHITECTURE.md`` / ``docs/api/README.md`` /
``docs/api/interfaces.md`` 里的「N 工具」「N 叶子命令」是手写的——过去漂移过两次
（MCP 9→10、CLI 38→40）。这里把数字变成契约：改代码不改文档，测试即红。
"""

from __future__ import annotations

import argparse
from pathlib import Path

from atst.cli.parser import build_parser
from atst.server.mcp._tools_spec import TOOLS

ROOT = Path(__file__).resolve().parents[2]


def _leaf_commands(parser: argparse.ArgumentParser) -> int:
    """递归数叶子子命令（没有下一级 subparser 的节点）。"""
    actions = [
        action for action in parser._actions if isinstance(action, argparse._SubParsersAction)
    ]
    if not actions:
        return 1
    return sum(_leaf_commands(child) for action in actions for child in action.choices.values())


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_architecture_md_matches_runtime_surface() -> None:
    text = _read("docs/ARCHITECTURE.md")
    leaf = _leaf_commands(build_parser())
    assert f"{leaf} 叶子命令" in text, f"ARCHITECTURE.md 未同步 CLI 叶子命令数 {leaf}"
    assert f"（{len(TOOLS)} 工具）" in text, f"ARCHITECTURE.md 未同步 MCP 工具数 {len(TOOLS)}"


def test_api_readme_matches_runtime_surface() -> None:
    text = _read("docs/api/README.md")
    assert f"MCP stdio 工具（{len(TOOLS)} 项" in text, (
        f"docs/api/README.md 未同步 MCP 工具数 {len(TOOLS)}"
    )


def test_api_interfaces_matches_runtime_surface() -> None:
    text = _read("docs/api/interfaces.md")
    leaf = _leaf_commands(build_parser())
    assert f"MCP stdio（{len(TOOLS)} 工具）" in text, (
        f"docs/api/interfaces.md 未同步 MCP 工具数 {len(TOOLS)}"
    )
    assert f"{leaf} 个叶子命令" in text, f"docs/api/interfaces.md 未同步 CLI 叶子命令数 {leaf}"
