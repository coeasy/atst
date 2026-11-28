"""阶段 5 第 4 条：``amount`` 的"缺失"不许冒充"零成交"。

方案原文：*"为 amount/OHLC/volume 的零值和缺失建立原始报文对照。只有上游明确表示零时
才返回 0；字段不可用时返回明确缺失/告警或失败，不能伪造完整数据。"*

实测事实（2026-11-28，本机现算）::

    bars('sh600519', provider='sina',      period='day', count=3) -> amount [0.0, 0.0, 0.0]  告警 []
    bars('sh600519', provider='tencent',   period='day', count=3) -> amount [0.0, 0.0, 0.0]  告警 [web_tencent_amount_all_zero]
    bars('sh600519', provider='eastmoney', period='day', count=3) -> amount [6842335769.0, ...] 告警 []

新浪那一行是缺陷：日线端点根本不返回 ``amount``，解析成 ``0.0`` 之后 wire 上一个字都不
说，调用方拿 ``amount == 0`` 算均价会得到 ``inf``——与"这只票当天零成交"完全同形。

本文件钉住三件事：
一 整批全 0 → ``web_amount_all_zero``（腾讯仍用它自己的历史码，不改名）；
二 **部分**行为 0 → ``web_amount_partially_missing``（此前完全静默）；
三 真有成交额时不许多嘴（eastmoney 那种整批有值的结果，零告警）。
"""

from __future__ import annotations

import json

import pytest

from atst.diagnostics import WarningCode, warning_sink
from atst.domain.models import Bar
from atst.sources._paginate import warn_amount_all_zero, warn_amount_unavailable
from atst.sources.sina.adapters import SinaHistoryKlineSource

pytestmark = pytest.mark.unit


def _bar(amount: float, *, day: str = "2026-11-27") -> Bar:
    return Bar(
        datetime=f"{day} 00:00",
        open=10.0,
        high=11.0,
        low=9.0,
        close=10.5,
        volume=1000,
        amount=amount,
    )


class TestTheGenericHelper:
    def test_all_zero_uses_the_source_agnostic_code(self) -> None:
        with warning_sink() as caveats:
            warn_amount_unavailable([_bar(0.0), _bar(0.0)], "sh600519", "新浪")
        assert [item.code for item in caveats] == [WarningCode.WEB_AMOUNT_ALL_ZERO]
        assert "新浪" in caveats[0].message and "sh600519" in caveats[0].message

    def test_all_zero_can_keep_a_source_specific_code(self) -> None:
        """腾讯有历史码 ``web_tencent_amount_all_zero``：换名等于让下游分流规则失配。"""
        with warning_sink() as caveats:
            warn_amount_all_zero([_bar(0.0), _bar(0.0)], "sh600519")
        assert [item.code for item in caveats] == [WarningCode.WEB_TENCENT_AMOUNT_ALL_ZERO]
        assert "腾讯" in caveats[0].message

    def test_partial_zeros_are_named_with_their_count(self) -> None:
        with warning_sink() as caveats:
            warn_amount_unavailable(
                [_bar(0.0), _bar(1.2e9), _bar(0.0), _bar(3.0e8)], "sh600519", "新浪"
            )
        assert [item.code for item in caveats] == [WarningCode.WEB_AMOUNT_PARTIALLY_MISSING]
        message = caveats[0].message
        assert "2/4" in message, f"没有说清缺了几行：{message}"
        assert "缺失" in message and "零成交" in message, f"没把「缺失」与「零成交」分开：{message}"

    def test_a_fully_populated_batch_is_silent(self) -> None:
        with warning_sink() as caveats:
            warn_amount_unavailable([_bar(1.0), _bar(2.0)], "sh600519", "东财")
        assert caveats == []

    def test_an_empty_batch_is_silent(self) -> None:
        """0 行时"整批全 0"是个恒真命题：在这里报会变成每次空结果都多一条噪声。"""
        with warning_sink() as caveats:
            warn_amount_unavailable([], "sh600519", "新浪")
        assert caveats == []


class TestTheSinaPath:
    """新浪日线：真实响应里没有 ``amount`` 字段，必须走到告警，而不是静默 0。"""

    def _source(self) -> SinaHistoryKlineSource:
        from atst.sources.base import RateLimiter

        source = SinaHistoryKlineSource(max_retries=0)
        source.rate_limiter = RateLimiter()
        return source

    def test_daily_bars_without_amount_are_reported(self, monkeypatch: pytest.MonkeyPatch) -> None:
        payload = [
            {
                "day": "2026-11-25",
                "open": "10",
                "high": "11",
                "low": "9",
                "close": "10.5",
                "volume": "1000",
            },
            {
                "day": "2026-11-26",
                "open": "10",
                "high": "11",
                "low": "9",
                "close": "10.6",
                "volume": "1200",
            },
        ]
        source = self._source()
        monkeypatch.setattr(source, "_request_text", lambda *a, **k: json.dumps(payload))
        with warning_sink() as caveats:
            bars = source.fetch_bars("sh600519", period="day", count=2)
        assert len(bars) == 2
        assert [item.code for item in caveats] == [WarningCode.WEB_AMOUNT_ALL_ZERO], (
            "新浪日线缺 amount 却零告警：0.0 会在 wire 上冒充零成交"
        )

    def test_bars_with_a_real_amount_are_silent(self, monkeypatch: pytest.MonkeyPatch) -> None:
        payload = [
            {
                "day": "2026-11-25",
                "open": "10",
                "high": "11",
                "low": "9",
                "close": "10.5",
                "volume": "1000",
                "amount": "1050000",
            },
        ]
        source = self._source()
        monkeypatch.setattr(source, "_request_text", lambda *a, **k: json.dumps(payload))
        with warning_sink() as caveats:
            bars = source.fetch_bars("sh600519", period="day", count=1)
        assert bars[0].amount == 1050000.0
        assert caveats == [], "上游明明给了成交额，却还是报了缺失"
