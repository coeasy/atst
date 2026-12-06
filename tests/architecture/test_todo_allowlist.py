# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""``TODO`` / ``FIXME`` 只允许出现在模板生成器里（2026-12 复审 阶段 0）。

判据是**派生**的：扫描 ``atst/`` 全部 ``.py``，任何清单外的标记即红。
这样「新欠一笔债」必须同时改 `docs/tech-debt.md` 与本清单，不会被悄悄塞进代码。
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / "atst"

#: 模板生成器：这里的 TODO 是「YAML 规范待人工补全字段布局」，不是未完成实现。
_ALLOWED = {
    "atst/protocol/generic.py",
    "atst/protocol/prober.py",
    "atst/tools/codegen.py",
    "atst/transport/sniff.py",
    #: 扫描器自身：正则字面量里出现 TODO/FIXME 是判据，不是债务。
    "atst/tools/check_originality.py",
}

_MARKER = re.compile(r"\b(TODO|FIXME)\b")


def test_todo_markers_stay_inside_templates() -> None:
    found: dict[str, list[int]] = {}
    for path in sorted(PKG.rglob("*.py")):
        relative = path.relative_to(ROOT).as_posix()
        if "__pycache__" in relative:
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if _MARKER.search(line):
                found.setdefault(relative, []).append(lineno)

    outside = {path: lines for path, lines in found.items() if path not in _ALLOWED}
    assert not outside, (
        f"TODO/FIXME 出现在模板白名单之外: {outside}；"
        f"要么完成它，要么登记进 docs/tech-debt.md 并同步本测试的 _ALLOWED"
    )
