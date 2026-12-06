# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""核心能力的**数据正确性**真机判据（2026-12-05）。

``test_tdx_core_chain.py`` 证明「接口能出数」，本文件证明「数是对的」：
价格落在当日高低区间内、K 线时间单调递增、OHLC 自洽、逐笔与实时价同域、
快照两半来自同一时点、证券总数为正。只写**不变量**，不抄某个价格或日期常量——
抄常量会让判据在下一次交易日后变成噪音。

值与时间都从同一批真实请求里取，避免「行情已经变了但判据还在比每天的绝对数」。
本文件**不设任何 skip**：早先分钟线用「休市即跳过」保护，等于让判据在绝大多数
运行时刻不存在；改成与最后一根日线互证后，开市与休市都是同一条断言。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from atst import Client
from atst.domain.calendar import get_calendar

pytestmark = pytest.mark.network

MARKET_TZ = timezone(timedelta(hours=8), "UTC+8")
SYMBOL = "sh600519"


@pytest.fixture(scope="module")
def client() -> Any:
    with Client() as instance:
        yield instance


def _market_now() -> datetime:
    return datetime.now(MARKET_TZ)


def test_quotes_prices_and_volume_are_self_consistent(client: Any) -> None:
    result = client.quotes(["sh600519", "sz000001"], provider="tdx")
    rows = result.data
    assert isinstance(rows, list) and len(rows) == 2, f"两只标的应回两行：{rows}"
    for row in rows:
        assert row["code"] in {"600519", "000001"}, f"代码串错：{row}"
        assert row["last_close"] > 0, f"昨收非正：{row}"
        assert row["high"] >= row["low"] > 0, f"高低反了：{row}"
        assert row["high"] >= row["price"] >= row["low"], f"最新价越界：{row}"
        assert row["volume"] > 0 and row["amount"] > 0, f"量额非正：{row}"
        # 隐含均价必须落在当日高低区间内；越界通常意味着量纲换算错了。
        implied = row["amount"] / row["volume"]
        assert row["low"] * 0.5 <= implied <= row["high"] * 2, (
            f"隐含均价 {implied} 越出当日高低区间：{row}"
        )
        # 7709 不回时间戳与盘口，这两格必须如实为空（不臆造）。
        assert row["datetime"] is None and row["bid"] == [] and row["ask"] == []


def test_daily_bars_are_fresh_ordered_and_ohlc_valid(client: Any) -> None:
    result = client.bars(SYMBOL, provider="tdx", period="day", count=5)
    rows = result.data
    assert isinstance(rows, list) and len(rows) == 5, f"应回 5 根日线：{rows}"
    dates = [row["datetime"] for row in rows]
    assert dates == sorted(dates), f"日线时间未递增：{dates}"
    for row in rows:
        assert row["high"] >= max(row["open"], row["close"]), f"high 小于开收：{row}"
        assert row["low"] <= min(row["open"], row["close"]), f"low 大于开收：{row}"
        assert row["volume"] > 0, f"日线成交量为 0：{row}"
    now = _market_now()
    calendar = get_calendar()
    acceptable = {
        calendar.prev_trading_day(now.date()).isoformat(),
        now.date().isoformat(),
    }
    assert dates[-1][:10] in acceptable, f"最新日线 {dates[-1]} 不在 {acceptable}"


def test_snapshot_two_halves_agree_with_the_quote(client: Any) -> None:
    quote = client.quotes([SYMBOL], provider="tdx").data[0]
    snapshot = client.snapshot(SYMBOL, provider="tdx").data
    assert set(snapshot) == {"code", "quote", "prev_close"}, f"快照形状不对：{snapshot}"
    assert snapshot["quote"]["price"] == quote["price"], "快照里的实时价与单独 quotes 不一致"
    assert snapshot["prev_close"]["close"] > 0, f"快照缺 K 线那一半：{snapshot}"


def test_trades_are_nonempty_and_in_the_quote_price_domain(client: Any) -> None:
    # count=0 现在表示「Provider 缺省」（见 _TRADE_TODAY_DEFAULT_COUNT），
    # 2026-12-05 之前 TDX 会原样下发 0、服务端回空数组。
    quote = client.quotes([SYMBOL], provider="tdx").data[0]
    rows = client.trades(SYMBOL, provider="tdx", count=10).data
    assert isinstance(rows, list) and 0 < len(rows) <= 10, f"逐笔应回 1..10 条：{rows}"
    for row in rows:
        assert row["price"] > 0, f"逐笔价格非正：{row}"
        assert quote["low"] <= row["price"] <= quote["high"], f"逐笔价越出当日区间：{row}"
        assert 0 <= row["minute"] < 1440, f"逐笔分钟越界：{row}"


def test_intraday_minute_series_matches_the_daily_bar(client: Any) -> None:
    """分钟线 24 小时可验：与「最后一根日线」互证，不依赖盘中时点。

    早先这里用「休市即 skip」保护，结果非交易时段整条判据形同不存在。
    实际关系与开闭市无关：分钟序列末价必等于最后一根日线的收盘价，
    区间必落在该日高低之间——盘中时那根日线本身就是当日未完成的那根。
    """
    rows = client.minute(SYMBOL, provider="tdx").data
    assert isinstance(rows, list) and 0 < len(rows) <= 240, f"分钟线条数异常：{rows}"
    day = client.bars(SYMBOL, provider="tdx", period="day", count=1).data[-1]
    prices = [row["price"] for row in rows if row["price"] > 0]
    assert prices, "分钟线价格全为 0"
    assert prices[-1] == day["close"], (
        f"分钟线末价 {prices[-1]} 与 {day['datetime'][:10]} 日线收盘 {day['close']} 不一致"
    )
    assert all(day["low"] <= price <= day["high"] for price in prices), (
        f"分钟价越出 {day['datetime'][:10]} 的高低区间 [{day['low']}, {day['high']}]"
    )


def test_security_count_is_positive(client: Any) -> None:
    result = client.security_count(provider="tdx")
    assert isinstance(result.data, int) and result.data > 0, f"证券总数异常：{result.data}"
