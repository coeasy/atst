# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""``0x0FC5`` 的 ``count=0`` 必须走 Provider 缺省（2026-12-05 盘中实测回归）。

MCP ``get_trades`` 的 inputSchema 明写 ``zero means provider default``；此前
TDX 把 0 原样下发，服务端回 0 条——CLI ``atst trades sh600519 --provider tdx``
在交易时段拿到空数组，而同一能力的 tencent 缺省回 70 条。这里直接在请求体
那一层钉住语义，避免四张面各写一份默认值。
"""

from __future__ import annotations

import struct
from typing import Any

import pytest

from atst.client import TdxClient
from atst.client._templates_standard import _TRADE_TODAY_DEFAULT_COUNT
from atst.errors import ValidationError
from atst.protocol.commands import CMD


class _RecordingPool:
    """抓到请求体就停，不真正发包。"""

    def __init__(self) -> None:
        self.calls: list[tuple[int, bytes]] = []

    def request(self, cmd: int, body: bytes, *, timeout: Any = None) -> Any:
        self.calls.append((cmd, body))
        raise AssertionError("已抓到请求体")


def _requested_count(count: int) -> int:
    pool = _RecordingPool()
    client = TdxClient(pool=pool)
    with pytest.raises(AssertionError, match="已抓到请求体"):
        client.trade_today("sh600519", count=count)
    assert len(pool.calls) == 1
    cmd, body = pool.calls[0]
    assert cmd == CMD["trade_today"]
    assert len(body) == 12
    return struct.unpack("<H6sHH", body)[3]


def test_zero_count_uses_the_provider_default() -> None:
    assert _requested_count(0) == _TRADE_TODAY_DEFAULT_COUNT > 0


def test_explicit_positive_count_is_sent_verbatim() -> None:
    assert _requested_count(7) == 7
    assert _requested_count(480) == 480


def test_invalid_negative_count_still_fails_closed() -> None:
    with pytest.raises(ValidationError):
        _requested_count(-1)
