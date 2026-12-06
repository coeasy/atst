# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""`docs/tdx_status.md` 矩阵表的机械判据（2026-12-05）。

那份文档开头写着「本表的『实测』列与代码同源」，并点名本文件是它的判据——但在本文件
出现之前，这句话没有任何东西兑现：表里可以写一个账本里根本不存在的命令号，可以把一条
offline 命令标成 ✅，也可以在新停答一条命令时整格漏掉，全量测试照样全绿。

三条轴：

1. **存在性**：表里出现的每个命令号都必须在 :mod:`atst.protocol.commands` 账本里。
2. **一致性**：✅ 当且仅当账本 ``online`` 且 ``verified``；⛔ 必须是**真发不出去**的
   （``offline`` 且不在 :data:`atst.client.core._OFFLINE_FALLBACK_OK` 放行名单里）；
   ⚠️ 是其余所有「发得出去但内容不可采信 / 发不出去且本就没有入口」的行。
3. **完备性**：账本里每一条 ``offline`` / ``degraded`` 的标准族命令，在表里必须有且仅有
   一行——新增一条停答命令却忘了登记，这一格会当场红。

另外校验 §一之二 与 :class:`atst.domain.models.Quote` 的字段名一致：文档声称那三格
「恒空」是在描述真实字段，删掉字段或改解析器开始填它们，都要有人先来改文档。
"""

from __future__ import annotations

import dataclasses
import re
from pathlib import Path

import pytest

from atst.client.core import _OFFLINE_FALLBACK_OK
from atst.domain.models import Quote
from atst.protocol.commands import (
    STATUS_DEGRADED,
    STATUS_OFFLINE,
    Family,
    by_status,
    get_command,
)

_ROOT = Path(__file__).resolve().parents[2]
_DOC = _ROOT / "docs" / "tdx_status.md"

#: 账本上「发不出去」（``offline`` 且不在放行名单），但表里读 ⚠️ 而不是 ⛔ 的命令。
#: ⛔ 的含义是「结构化入口上一发就炸」；这些号的共同点是**没有结构化入口**，调用方不是
#: 拿到异常，而是压根找不到这个能力（或只能经通用 ``request`` 手工发包）。名单显式登记
#: 理由——将来给它们补上入口，这条判据会要求文档把格子改成 ⛔。
_WARN_DESPITE_BLOCKED = {
    0x0450: "包内无解析器、无客户端方法",
    0x053E: "有解析器但无客户端方法，只能经通用 request 手工发包",
    0x0FEB: "无解析器、无客户端方法",
}

_HEX = re.compile(r"0x([0-9A-Fa-f]{4})")
_ROW = re.compile(r"^\|(.+)\|\s*$")


def _doc_text() -> str:
    return _DOC.read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    """取 ``heading`` 到下一个同级标题之间的正文。"""
    start = text.index(heading)
    rest = text[start + len(heading) :]
    nxt = rest.find("\n## ")
    return rest if nxt < 0 else rest[:nxt]


def _rows(text: str, heading: str) -> list[tuple[str, str, str, str]]:
    """解析一张 markdown 表，返回 ``(接口, 命令, 实测, 说明)`` 四元组。"""
    parsed: list[tuple[str, str, str, str]] = []
    for line in _section(text, heading).splitlines():
        match = _ROW.match(line.strip())
        if not match:
            continue
        cells = [cell.strip() for cell in match.group(1).split("|")]
        if len(cells) != 4:
            continue
        if set(cells[0]) <= set("-: ") or cells[0] == "接口":
            continue
        parsed.append((cells[0], cells[1], cells[2], cells[3]))
    return parsed


def _table() -> list[tuple[str, str, str, str]]:
    return _rows(_doc_text(), "## 一、7709 标准行情族")


def _verdict(cell: str) -> str:
    """把「实测」单元格归一成 ``green`` / ``warn`` / ``blocked`` 三档。"""
    for mark, name in (("✅", "green"), ("⚠️", "warn"), ("⛔", "blocked")):
        if mark in cell:
            return name
    raise AssertionError(f"「实测」列没有 ✅/⚠️/⛔ 标记：{cell!r}")


def _classify(command_cmd: int) -> str:
    """账本 + 客户端拦截名单推出的**应然**分档。"""
    command = get_command(command_cmd, Family.STANDARD)
    assert command is not None, f"{command_cmd:#06x} 不在账本里"
    if command.status == STATUS_OFFLINE:
        if command_cmd in _OFFLINE_FALLBACK_OK:
            return "warn"
        return "blocked"
    if command.status == STATUS_DEGRADED or not command.verified:
        return "warn"
    return "green"


def test_every_documented_command_exists_in_the_ledger() -> None:
    unknown: list[str] = []
    for name, cell, _verdict_cell, _note in _table():
        for hex_id in _HEX.findall(cell):
            if get_command(int(hex_id, 16), Family.STANDARD) is None:
                unknown.append(f"{name}: 0x{hex_id}")
    assert unknown == [], f"矩阵表引用了账本里不存在的命令号：{unknown}"


def test_documented_verdicts_match_the_ledger() -> None:
    offenders: list[str] = []
    for name, cell, verdict_cell, _note in _table():
        ids = _HEX.findall(cell)
        if not ids:
            # 「组合面」这类没有单条命令的行（snapshot = quotes + bars），账本无从对拍。
            assert verdict_cell.strip().startswith("✅"), (
                f"{name} 没有命令号可对拍，只能是组合面且必须 ✅"
            )
            continue
        command_cmd = int(ids[0], 16)
        expected = _classify(command_cmd)
        actual = _verdict(verdict_cell)
        if expected == actual:
            continue
        # 唯一允许的错位：账本说发不出去，但这条命令根本没有结构化入口，
        # 于是文档读 ⚠️ 而不是 ⛔。名单外的任何错位都算漂移。
        if expected == "blocked" and actual == "warn" and command_cmd in _WARN_DESPITE_BLOCKED:
            continue
        offenders.append(f"{name} (0x{ids[0]}): 文档 {actual} ≠ 账本 {expected}")
    assert offenders == [], f"矩阵表与账本不一致：{offenders}"


def test_warn_despite_blocked_allowlist_has_no_rot() -> None:
    """豁免名单不许长毛：登记过的命令必须仍然「发不出去且没有结构化入口」。"""
    for command_cmd, reason in _WARN_DESPITE_BLOCKED.items():
        assert reason.strip(), f"{command_cmd:#06x} 的豁免没有写理由"
        assert _classify(command_cmd) == "blocked", (
            f"{command_cmd:#06x} 已经发得出去了，豁免该删：{reason}"
        )


def test_every_offline_or_degraded_command_is_documented_once() -> None:
    documented: dict[int, int] = {}
    for _name, cell, _verdict_cell, _note in _table():
        for hex_id in _HEX.findall(cell):
            documented[int(hex_id, 16)] = documented.get(int(hex_id, 16), 0) + 1

    required = {
        command.cmd
        for status in (STATUS_OFFLINE, STATUS_DEGRADED)
        for command in by_status(status, Family.STANDARD)
    }
    missing = sorted(required - set(documented))
    duplicated = sorted(cmd for cmd, count in documented.items() if count > 1)
    assert missing == [], f"账本里停答/降级的命令没有登记进矩阵表：{[hex(c) for c in missing]}"
    assert duplicated == [], f"矩阵表重复登记命令：{[hex(c) for c in duplicated]}"


@pytest.mark.parametrize("field", ["datetime", "bid", "ask"])
def test_empty_columns_section_names_real_quote_fields(field: str) -> None:
    """§一之二 声称三格恒空——那三格必须是 ``Quote`` 的真实字段名。"""
    names = {item.name for item in dataclasses.fields(Quote)}
    assert field in names, f"Quote 已无字段 {field!r}，§一之二 的描述失效"
    assert f"`{field}`" in _doc_text(), f"§一之二 没有提到字段 {field!r}"
