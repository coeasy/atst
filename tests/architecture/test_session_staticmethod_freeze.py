# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""``_session_*.py`` 禁止静态方法（2026-12 复审 A1，阶段 2 已收口）。

183 个 ``@staticmethod`` 曾是 A1 的量化形状：它们结构上无法感知会话来源、无法接收
请求预算、各自用进程级共享 client。2026-12-04 已全部改为实例方法，统一经
``self._source()`` / ``self._http()`` 走会话级预算与生命周期。

判据从"只减不增的冻结阀"升级为**零容忍**：重新出现一个静态方法就红。
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ROOT / "atst" / "sources"


def _staticmethod_count() -> dict[str, int]:
    """按 AST 数**函数上的装饰器**，不数注释/文档字符串里的字样。"""
    counts: dict[str, int] = {}
    for path in sorted(SOURCES.glob("_session_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        counts[path.name] = sum(
            1
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and any(
                isinstance(dec, ast.Name) and dec.id == "staticmethod"
                for dec in node.decorator_list
            )
        )
    return counts


def test_no_staticmethod_remains_in_session_mixins() -> None:
    counts = {name: n for name, n in _staticmethod_count().items() if n}
    assert counts == {}, (
        f"session 域 Mixin 里又出现 @staticmethod：{counts}；"
        "取数方法必须是实例方法（走 self._source / self._http），"
        "否则预算与生命周期再次失守"
    )


def test_modules_are_covered_by_the_scan() -> None:
    """防空转：扫描器一条模块都没找到时，上一条判据会变成永真。"""
    assert len(_staticmethod_count()) >= 10


def test_every_session_mixin_declares_the_runtime_protocol() -> None:
    """阶段 2 类型闸门：Mixin 必须显式声明 ``SessionRuntime``。

    ``self._source`` / ``self._http`` 是组合类的成员，而 Mixin 单独做类型检查时
    看不见它们。显式继承 Protocol 既让 mypy 认得这两个成员，也把"这个 Mixin 只能
    挂在具备会话运行时的组合类上"写进结构，防止将来有人把 Mixin 复用到裸类上。
    """
    offenders: dict[str, list[str]] = {}
    for path in sorted(SOURCES.glob("_session_*.py")):
        if path.stem == "_session_runtime":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            if not node.name.endswith("Mixin"):
                continue
            bases = {base.id for base in node.bases if isinstance(base, ast.Name)}
            if "SessionRuntime" not in bases:
                offenders.setdefault(path.name, []).append(node.name)

    assert offenders == {}, (
        f"以下 Mixin 未声明 SessionRuntime：{offenders}；"
        "请继承 atst.sources._session_runtime.SessionRuntime，"
        "否则 mypy 无法校验 self._source / self._http 的调用"
    )
