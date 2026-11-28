# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""LocalDaySink 增量落盘测试（P1-3 §4）。

覆盖：
* 全量首写：空文件 → 写入后 DayBarReader 回读一致；
* 断点续传：仅拉取本地末日期之后的新日线；
* 幂等：重跑不产生重复记录；
* prev_close 链：新记录上日收盘 = 前条收盘；
* `sync_daily` capability 批量增量同步 + fake tdx。
"""

from __future__ import annotations

import struct
import threading
from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest

from atst.client.api import Client
from atst.domain.models import Bar
from atst.errors import TdxError
from atst.reader.formats import DayBarReader
from atst.reader.profile import DataProfile, PriceEncoding, TimeEncoding
from atst.runtime.kernel import UnifiedRuntime
from atst.sink.local_day import LocalDaySink

_SCALE = 100

#: 自定义 YYYYMMDD + FLOAT32 档案：内置档案里没有这种组合，但它正是
#: 「写回必抛 struct.error」的触发面（P0-1）。
_FLOAT32_PROFILE = DataProfile(
    name="custom_float32_day",
    price_scale=1,
    price_encoding=PriceEncoding.FLOAT32,
    time_encoding=TimeEncoding.YYYYMMDD,
    record_size=32,
)


def _bar(date: str, close: float, *, base: float | None = None) -> Bar:
    """构造一条日线（open≈close-1, high=close+2, low=close-3, 全为正价）。"""
    if base is None:
        base = close - 1.0
    return Bar(
        datetime=f"{date} 15:00:00",
        open=round(base + 1, 4),
        high=round(base + 3, 4),
        low=round(base - 1, 4),
        close=close,
        volume=1_000_000,
        amount=float(close * 1_000_000),
    )


def _build_day_file(path: Path, dates: Sequence[str], closes: Sequence[float]) -> None:
    """构造已有 .day 文件（int+scale 布局，升序日期）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    recs = []
    for i, (date, close) in enumerate(zip(dates, closes, strict=False)):
        y, m, d = (int(x) for x in date.split("-"))
        date_raw = y * 10000 + m * 100 + d
        o = int(round((close - 1) * _SCALE))
        h = int(round((close + 2) * _SCALE))
        lo = int(round((close - 3) * _SCALE))
        c = int(round(close * _SCALE))
        prev = int(round((closes[i - 1] if i else close) * _SCALE))
        recs.append(
            struct.pack(
                "<IIIIIfII", date_raw, o, h, lo, c, float(close * 1_000_000), 1_000_000, prev
            )
        )
    path.write_bytes(b"".join(recs))


def _read_back(path: Path) -> list[Bar]:
    return DayBarReader("a_share_day").read(path, output="model")


@pytest.fixture()
def vipdoc(tmp_path: Path) -> Iterator[Path]:
    yield tmp_path


# --------------------------------------------------------------------------- #
# LocalDaySink.sync
# --------------------------------------------------------------------------- #
class TestSync:
    def test_full_first_write_roundtrip(self, vipdoc: Path) -> None:
        """空文件全量首写：新增 3 条，回读一致。"""
        sink = LocalDaySink(vipdoc)
        bars = [_bar("2026-01-02", 10.0), _bar("2026-01-05", 10.5), _bar("2026-01-06", 11.0)]
        res = sink.sync("sh600519", lambda o, c: bars)
        assert res.added == 3
        assert res.existed == 0
        path = vipdoc / "sh" / "lday" / "sh600519.day"
        assert res.path == str(path)
        read = _read_back(path)
        assert [b.datetime[:10] for b in read] == ["2026-01-02", "2026-01-05", "2026-01-06"]
        assert [b.close for b in read] == [10.0, 10.5, 11.0]
        assert [b.volume for b in read] == [1_000_000] * 3
        # prev_close 链：首条取 open，其后取前条 close
        assert read[0].extra["prev_close"] == 10.0
        assert read[1].extra["prev_close"] == 10.0
        assert read[2].extra["prev_close"] == 10.5

    def test_breakpoint_resume_appends_only_new(self, vipdoc: Path) -> None:
        """断点续传：本地末日期之后的新日线才追加。"""
        path = vipdoc / "sh" / "lday" / "sh600519.day"
        _build_day_file(path, ["2026-01-02", "2026-01-05"], [10.0, 10.5])
        sink = LocalDaySink(vipdoc)
        fetched = [_bar("2026-01-05", 10.5), _bar("2026-01-06", 11.0), _bar("2026-01-07", 11.5)]
        res = sink.sync("sh600519", lambda o, c: fetched)
        assert res.added == 2
        assert res.existed == 2
        read = _read_back(path)
        assert [b.datetime[:10] for b in read] == [
            "2026-01-02",
            "2026-01-05",
            "2026-01-06",
            "2026-01-07",
        ]
        assert [b.close for b in read] == [10.0, 10.5, 11.0, 11.5]
        # 跨断点 prev_close：新首条 = 本地末条 close
        assert read[2].extra["prev_close"] == 10.5

    def test_idempotent_rerun_no_duplicates(self, vipdoc: Path) -> None:
        """幂等：重跑同一数据源，不再新增、不产生重复记录。"""
        sink = LocalDaySink(vipdoc)
        bars = [_bar("2026-01-02", 10.0), _bar("2026-01-05", 10.5)]
        r1 = sink.sync("sh600519", lambda o, c: bars)
        assert r1.added == 2
        r2 = sink.sync("sh600519", lambda o, c: bars)
        assert r2.added == 0
        read = _read_back(vipdoc / "sh" / "lday" / "sh600519.day")
        assert len(read) == 2

    def test_fetched_newest_first_is_normalized(self, vipdoc: Path) -> None:
        """fetch 返回最新在前（网络序）也能正确升序落盘。"""
        sink = LocalDaySink(vipdoc)
        bars = [_bar("2026-01-06", 11.0), _bar("2026-01-05", 10.5), _bar("2026-01-02", 10.0)]
        sink.sync("sh600519", lambda o, c: bars)
        read = _read_back(vipdoc / "sh" / "lday" / "sh600519.day")
        assert [b.datetime[:10] for b in read] == ["2026-01-02", "2026-01-05", "2026-01-06"]

    def test_dict_input_coerced(self, vipdoc: Path) -> None:
        """fetch 返回 dict 形态也能写入（容忍客户端 dict 输出）。"""
        sink = LocalDaySink(vipdoc)
        bars = [
            {
                "datetime": "2026-01-02",
                "open": 10.0,
                "high": 11.0,
                "low": 9.0,
                "close": 10.0,
                "volume": 100,
                "amount": 1000.0,
            }
        ]
        res = sink.sync("sh600519", lambda o, c: bars)
        assert res.added == 1
        read = _read_back(vipdoc / "sh" / "lday" / "sh600519.day")
        assert read[0].close == 10.0
        assert read[0].volume == 100

    def test_multi_window_backfill(self, vipdoc: Path) -> None:
        """本地为空 + 数据超过单窗口 → 多窗口回填（offset 递增）。"""
        calls: list[tuple[int, int]] = []

        def fake_fetch(offset: int, count: int) -> list[Bar]:
            calls.append((offset, count))
            if offset >= 8:  # 共 8 根，之后没有更多历史
                return []
            return [
                _bar(f"2026-01-{2 + i:02d}", float(100 + i))
                for i in range(offset, min(offset + count, 8))
            ]

        sink = LocalDaySink(vipdoc)
        res = sink.sync("sh600519", fake_fetch, chunk=2)
        assert res.added == 8
        assert calls[0] == (0, 2)
        assert calls[1] == (2, 2)
        assert calls[2] == (4, 2)
        assert calls[3] == (6, 2)
        read = _read_back(vipdoc / "sh" / "lday" / "sh600519.day")
        assert len(read) == 8

    def test_future_profile_writes_open_interest(self, vipdoc: Path) -> None:
        """期货档案：末字段写持仓量（open_interest）而非上日收盘。"""
        sink = LocalDaySink(vipdoc, profile="future_day")
        bar = _bar("2026-01-02", 4100.0)
        bar.extra["open_interest"] = 12345
        res = sink.sync("sh600519", lambda o, c: [bar])
        assert res.added == 1
        # 回读（future_day 档案）：末字段解析为 open_interest
        path = sink.resolve("sh600519")
        read = DayBarReader("future_day").read(path, output="model")
        assert read[0].close == 4100.0
        assert read[0].extra["open_interest"] == 12345
        assert "prev_close" not in read[0].extra

    def test_float32_profile_roundtrip(self, vipdoc: Path) -> None:
        """P0-1：YYYYMMDD + FLOAT32 档案写回不再 struct.error，回读逐值一致。"""
        sink = LocalDaySink(vipdoc, profile=_FLOAT32_PROFILE)
        bars = [_bar("2026-01-02", 1700.53), _bar("2026-01-05", 1701.77)]
        res = sink.sync("sh600519", lambda o, c: bars)
        assert res.added == 2
        path = sink.resolve("sh600519")
        read = DayBarReader(_FLOAT32_PROFILE).read(path, output="model")
        assert [round(b.close, 2) for b in read] == [1700.53, 1701.77]
        assert [round(b.open, 2) for b in read] == [1700.53, 1701.77]
        assert [round(b.high, 2) for b in read] == [1702.53, 1703.77]
        assert [round(b.low, 2) for b in read] == [1698.53, 1699.77]
        assert read[0].volume == 1_000_000
        assert read[0].amount == pytest.approx(1700.53 * 1_000_000, rel=1e-6)
        # 末字段是 uint32，float32 前收盘写不进去 → 写 0 哨兵，reader 报「未知」
        assert read[0].extra["prev_close"] is None

    def test_uint32_bytes_unchanged(self, vipdoc: Path) -> None:
        """UINT32 档案字节布局保持原样（P0-1 修复不能动既有格式）。"""
        sink = LocalDaySink(vipdoc)
        sink.sync("sh600519", lambda o, c: [_bar("2026-01-02", 10.0)])
        raw = sink.resolve("sh600519").read_bytes()
        assert len(raw) == 32
        date_raw, o, h, lo, c = struct.unpack_from("<IIIII", raw, 0)
        assert date_raw == 20260102
        assert (o, h, lo, c) == (1000, 1200, 800, 1000)
        assert struct.unpack_from("<I", raw, 28)[0] == 1000  # prev_close 取 open

    def test_write_is_atomic_and_leaves_no_temp(self, vipdoc: Path) -> None:
        """P1-8：写入走临时文件 + 原子替换，落盘后不留 .tmp。"""
        sink = LocalDaySink(vipdoc)
        sink.sync("sh600519", lambda o, c: [_bar("2026-01-02", 10.0)])
        path = sink.resolve("sh600519")
        assert not list(path.parent.glob("*.tmp"))
        assert path.stat().st_size % 32 == 0

    def test_replace_failure_keeps_original_intact(
        self, vipdoc: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """P1-8：替换阶段失败不破坏既有文件，临时文件被清理。"""
        import atst.sink.local_day as mod

        path = vipdoc / "sh" / "lday" / "sh600519.day"
        _build_day_file(path, ["2026-01-02"], [10.0])
        before = path.read_bytes()

        def boom(src: object, dst: object) -> None:
            raise OSError("disk full")

        monkeypatch.setattr(mod.os, "replace", boom)
        sink = LocalDaySink(vipdoc)
        with pytest.raises(OSError):
            sink.sync("sh600519", lambda o, c: [_bar("2026-01-05", 10.5)])
        assert path.read_bytes() == before
        assert not list(path.parent.glob("*.tmp"))

    def test_concurrent_sync_no_lost_update(self, vipdoc: Path) -> None:
        """P1-8：同进程并发写同一文件，两个批次都不丢。"""
        sink = LocalDaySink(vipdoc)
        left = [_bar("2026-01-02", 10.0), _bar("2026-01-05", 10.5)]
        right = [_bar("2026-01-06", 11.0), _bar("2026-01-07", 11.5)]
        errors: list[BaseException] = []

        def run(bars: Sequence[Bar]) -> None:
            try:
                sink.sync("sh600519", lambda o, c: bars)
            except BaseException as exc:  # pragma: no cover - 失败时给断言用
                errors.append(exc)

        threads = [
            threading.Thread(target=run, args=(left,)),
            threading.Thread(target=run, args=(right,)),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert not errors
        read = _read_back(sink.resolve("sh600519"))
        assert [b.datetime[:10] for b in read] == [
            "2026-01-02",
            "2026-01-05",
            "2026-01-06",
            "2026-01-07",
        ]


# --------------------------------------------------------------------------- #
# sync_daily capability（Client → DirectProviderExecutor）
# --------------------------------------------------------------------------- #
class _FakeTdx:
    """最小 fake TDX 客户端：bars() 按内存中的日线应答，close() 记下被收尾的次数。

    ``_tdx_client`` 交出的就是**客户端本身**——31-C3 之后释放动作只发生在执行器那道
    :meth:`~atst.runtime.executor.DirectProviderExecutor._client_session` 保护区里，
    所以这里不再自带 ``__enter__``/``__exit__``，只留一个被 ``finally`` 调到的 ``close``。
    """

    def __init__(self, bars_by_symbol: dict[str, list[Bar]]) -> None:
        self._data = bars_by_symbol
        self.closes = 0

    def close(self) -> None:
        self.closes += 1

    def bars(
        self,
        symbol: str,
        *,
        period: str = "day",
        count: int = 320,
        start: int = 0,
        as_format: str = "dict",
    ) -> list[dict]:
        bars = self._data.get(symbol, [])
        window = bars[::-1][start : start + count]  # 模拟 start=0 最新在前
        if as_format == "dict":
            return [
                {
                    "datetime": b.datetime,
                    "open": b.open,
                    "high": b.high,
                    "low": b.low,
                    "close": b.close,
                    "volume": b.volume,
                    "amount": b.amount,
                }
                for b in window
            ]
        return window


def _client(
    bars_by_symbol: dict[str, list[Bar]],
    *,
    root: Path | None,
    fakes: list[_FakeTdx] | None = None,
) -> Client:
    runtime = UnifiedRuntime(vipdoc_root=None if root is None else str(root))

    def _fake_tdx_client(_timeout: float) -> _FakeTdx:
        # `_tdx_client` 现在收"这一跳的超时上界"（配置值与 deadline 剩余预算取小），
        # 交出的是客户端本身；释放由执行器的保护区在 finally 里做。
        fake = _FakeTdx(bars_by_symbol)
        if fakes is not None:
            fakes.append(fake)
        return fake

    runtime.executor._tdx_client = _fake_tdx_client
    return Client(runtime)


class TestSyncDailyCapability:
    def test_sync_daily_writes_and_reports(self, vipdoc: Path) -> None:
        bars = [_bar("2026-01-02", 10.0), _bar("2026-01-05", 10.5)]
        client = _client({"sh600519": bars, "sh600000": bars}, root=vipdoc)
        out = client.call("sync_daily", ["600519", "600000"], root=str(vipdoc)).data
        assert set(out) == {"600519", "600000"}
        assert out["600519"]["added"] == 2
        assert out["600519"]["last_date"] == "2026-01-05"
        # 文件可回读
        read = _read_back(vipdoc / "sh" / "lday" / "sh600519.day")
        assert len(read) == 2

    def test_sync_daily_requires_root(self) -> None:
        client = _client({}, root=None)
        with pytest.raises(TdxError, match="root"):
            client.call("sync_daily", ["600519"])

    def test_sync_daily_incremental(self, vipdoc: Path) -> None:
        """已有本地文件时仅补新日线。"""
        path = vipdoc / "sh" / "lday" / "sh600519.day"
        _build_day_file(path, ["2026-01-02"], [10.0])
        new_bar = _bar("2026-01-05", 10.5)
        client = _client({"sh600519": [new_bar]}, root=vipdoc)
        out = client.call("sync_daily", ["600519"], root=str(vipdoc)).data
        assert out["600519"]["added"] == 1
        assert out["600519"]["existed"] == 1
        read = _read_back(path)
        assert [b.datetime[:10] for b in read] == ["2026-01-02", "2026-01-05"]

    def test_sync_daily_releases_its_client_once(self, vipdoc: Path) -> None:
        """一只客户端服务整次批量落盘，用完**恰好**收尾一次——释放只在执行器那道保护区里。

        ``sync_daily`` 会为每个 symbol 调一次 ``fetch``，但客户端是一次一建：若哪天有人
        把它改成逐只建池，这里会先报出构造次数，而不是留下没人收尾的池。
        """
        bars = [_bar("2026-01-02", 10.0)]
        fakes: list[_FakeTdx] = []
        client = _client({"sh600519": bars, "sh600000": bars}, root=vipdoc, fakes=fakes)
        client.call("sync_daily", ["600519", "600000"], root=str(vipdoc))
        assert len(fakes) == 1, f"一次能力调用应当只建一份客户端：{len(fakes)}"
        assert [fake.closes for fake in fakes] == [1], fakes
