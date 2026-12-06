# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""``verify_interfaces.py`` 自身的判据契约（2026-12-05 两处假绿回归）。

* ``query:bars`` 曾用 ``--kwargs_json``，CLI 只认 ``--kwargs``；exit 2 被
  ``_run`` 无条件判成「argparse 正确拒绝」，于是**测了个错参数还报 OK**。
* ``security-list`` 账本已登记 offline，却因同时属于 TDX_IDS 而在 strict-alive
  发布门禁里年年报红——门禁拿"如实下线的能力"当发布失败。

这里把两条修正钉在结构层：普通探针不许声明 ``expect_parse_error``，
通用 ``query`` 探针必须带真实 ``--kwargs``，已登记 offline 的能力不参与
strict-alive 的 not_green 统计。
"""

from __future__ import annotations

import ast
import importlib.util
import sys
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = _ROOT / "scripts" / "verify_interfaces.py"


def _load() -> Any:
    spec = importlib.util.spec_from_file_location("_interface_matrix_under_test", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # dataclass 在模块未登记时反射 __module__ 会炸（cls.__module__ 找不到）。
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_only_declared_parse_error_probes_accept_exit_two() -> None:
    module = _load()
    marked = [p.id for p in module.PROBES if p.expect_parse_error]
    assert marked == ["parse-error:missing-required"], (
        f"只有显式登记的解析失败探针可以吃 exit 2，现在却有 {marked}；其余探针拿 exit 2 是假绿"
    )


def test_generic_query_probe_uses_the_real_cli_flag() -> None:
    module = _load()
    probe = next(p for p in module.PROBES if p.id == "query:bars")
    assert "--kwargs" in probe.argv
    assert "--kwargs_json" not in probe.argv


def test_known_offline_capabilities_are_excluded_from_strict_alive() -> None:
    module = _load()
    assert "security-list(tdx,offline)" in module.OFFLINE_IDS
    tree = ast.parse(_SCRIPT.read_text(encoding="utf-8"))
    # strict-alive 分支里的 not_green 必须带 OFFLINE_IDS 过滤，不能只看 status。
    filtered = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "not_green" for target in node.targets
        )
        and isinstance(node.value, ast.ListComp)
        and any(
            isinstance(gen.iter, ast.Name) and gen.iter.id == "results"
            for gen in node.value.generators
        )
        and "OFFLINE_IDS" in ast.unparse(node.value)
    ]
    assert filtered, "strict-alive 的 not_green 没有过滤 OFFLINE_IDS，发布门禁会永远红"
