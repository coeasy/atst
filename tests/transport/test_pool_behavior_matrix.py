# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""同步池 ↔ 异步池的**行为矩阵**对拍（复审 A6，第八批）。

已有的 ``test_pool_circuit_parity.py`` 只钉住熔断状态机；A6 的原始诉求是
「同一组故障注入，两侧断言相同的状态迁移」，覆盖的不止熔断，还有代际发布、
租约归还、退役槽位回收与空闲清扫。本文件把这几条状态迁移写进**同一份脚本**，
同步/异步各写一层``怎么调用``适配，``脚本``与``快照``只写一份。

为什么不比 ``health()`` 字典本身：同步面多带 ``last_error`` / ``score`` /
``stats``，异步面没有；那是诊断字段差异，不是状态机漂移。这里比的是两侧都有的
运行期事实：熔断计数、代际号、槽位租约/退役/连接状态、退役表长度、关闭标记。

脚本自身也要被钉住：必须真的经过「租约在飞 → 代际推进 → 租约归还 → 退役表排空」
和「空闲连接被回收」两条迁移，否则两边都不动也算相等，那是判据失明。
"""

from __future__ import annotations

import asyncio
import time as _wall_clock
from types import SimpleNamespace
from typing import Any

import pytest

from atst.errors import ConnectionFailed
from atst.protocol.commands import Family
from atst.transport import async_ as async_module
from atst.transport import pool as sync_module
from atst.transport.hosts import HostEntry

COOLDOWN = sync_module.CIRCUIT_COOLDOWN_SECONDS


class _ScriptedClock:
    """只按脚本走的 ``time.time()``；其余属性透传真实 ``time``。"""

    def __init__(self) -> None:
        self.now = 1_000.0

    def time(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds

    def __getattr__(self, name: str) -> Any:
        return getattr(_wall_clock, name)


class _DualLock:
    """同时支持 ``with`` 与 ``async with`` 的假连接锁。"""

    def __enter__(self) -> _DualLock:
        return self

    def __exit__(self, *_exc: object) -> bool:
        return False

    async def __aenter__(self) -> _DualLock:
        return self

    async def __aexit__(self, *_exc: object) -> bool:
        return False


class _SyncConn:
    """只带状态、绝不拨号的槽位连接替身（同步侧）。"""

    def __init__(self) -> None:
        self.connected = True
        self._lock = _DualLock()
        self.stats = SimpleNamespace(last_used=1.0, created_at=1.0)
        self.closed = False

    def close(self) -> None:
        self.closed = True
        self.connected = False


class _AsyncConn(_SyncConn):
    """异步侧的同构替身；只把 ``close`` 换成协程。"""

    async def close(self) -> None:  # type: ignore[override]
        self.closed = True
        self.connected = False


class _BizFailure(RuntimeError):
    """连接成功、交换失败——走业务失败加权路径。"""


def _events() -> list[tuple[str, Any]]:
    """一份脚本喂两张链：故障加权 → 代际推进 → 租约归还 → 空闲清扫 → 关停。"""
    return [
        ("fail", "conn"),
        ("fail", "conn"),
        ("fail", "conn"),  # 累计 3.0 → degraded
        ("allows", None),
        ("advance", 5.0),
        ("fail", "biz"),  # 业务失败按权重计
        ("allows", None),
        ("inject", None),  # 给当前代每个槽位塞一条假连接（不拨号）
        ("lease", None),  # 槽位 0 取租约
        ("current", None),  # 旧代仍有效
        ("update", None),  # 发布新代：槽位 0 在飞 → 退役；其余复用
        ("current", None),  # 旧代已经失效
        ("allows", None),  # 运行期健康随代际延续
        ("release", None),  # 归还租约 → 退役槽位被排空并摘表
        ("advance", 1_000.0),
        ("sweep", None),  # 假连接陈旧且无人占用 → 回收
        ("health", None),  # 只做观测，不改状态
        ("close", None),
        ("closed_update", None),  # 关停后热更新必须 fail-closed
    ]


def _snapshot(pool: Any, clock: _ScriptedClock) -> dict[str, Any]:
    """只取两张链都有的运行期事实，忽略诊断字段差异。"""

    def host_state(host: HostEntry) -> tuple[Any, ...]:
        opened_ago = (
            0.0
            if not host.circuit_opened_at
            else round((clock.now - host.circuit_opened_at) / COOLDOWN, 6)
        )
        return (
            host.circuit,
            host.failures,
            host.biz_failures,
            round(host.consec_weighted, 6),
            host.circuit_probe_inflight,
            host.last_error.split(":", 1)[0],
            opened_ago,
        )

    def slot_state(slot: Any) -> tuple[Any, ...]:
        return (
            slot.index,
            slot.key,
            slot.generation,
            slot.leases,
            slot.retired,
            bool(slot.conn is not None and slot.conn.connected),
        )

    return {
        "generation": pool._generation,
        "closed": pool._closed,
        "hosts": tuple(host_state(host) for host in pool.hosts),
        "slots": tuple(slot_state(slot) for slot in pool._slots),
        "retired": tuple(slot_state(slot) for slot in pool._retired_slots),
    }


def _trace_entry(label: str, payload: Any, pool: Any, clock: _ScriptedClock) -> tuple[Any, ...]:
    """把一步的副作用与状态快照拼成可逐项比较的轨迹项。"""
    if isinstance(payload, BaseException):
        effect: Any = ("raise", type(payload).__name__)
    elif label in {"allows", "current", "sweep"}:
        effect = (label, payload)
    else:
        effect = (label, None)
    return (effect, _snapshot(pool, clock))


def _drive_sync(events: list[tuple[str, Any]]) -> tuple[list[tuple[Any, ...]], dict[str, Any]]:
    pool = sync_module.ConnectionPool(
        [HostEntry("127.0.0.1", 7709, Family.STANDARD)],
        slots_per_host=2,
        handshake=False,
        heartbeat_interval=0,
        idle_timeout=0,  # 关掉后台清扫；只在脚本的 sweep 步显式打开，避免墙钟抢跑
        speedtest_threshold=10**6,
    )
    clock = _ScriptedClock()
    original = sync_module.time
    sync_module.time = clock
    meta: dict[str, Any] = {}
    trace: list[tuple[Any, ...]] = []
    try:
        for label, payload in events:
            if label == "advance":
                clock.advance(payload)
                continue
            if label == "fail":
                exc: BaseException = (
                    ConnectionFailed("连接被拒绝") if payload == "conn" else _BizFailure("交换超时")
                )
                pool._mark_failure(pool._slots[0], exc, generation=pool._generation)
                trace.append(_trace_entry(label, exc, pool, clock))
            elif label == "success":
                pool._mark_success(pool._slots[0], generation=pool._generation)
                trace.append(_trace_entry(label, None, pool, clock))
            elif label == "inject":
                for slot in pool._slots:
                    slot.conn = _SyncConn()
                trace.append(_trace_entry(label, None, pool, clock))
            elif label == "lease":
                slot = pool._slots[0]
                conn, generation = pool._acquire_lease(slot)
                meta["leased_slot"] = slot
                meta["leased_conn"] = conn
                trace.append(_trace_entry(label, generation, pool, clock))
            elif label == "release":
                pool._release_lease(meta["leased_slot"], meta["leased_conn"])
                trace.append(_trace_entry(label, None, pool, clock))
            elif label == "update":
                pool.update_hosts([HostEntry("127.0.0.1", 7709, Family.STANDARD)])
                trace.append(_trace_entry(label, None, pool, clock))
            elif label == "current":
                allowed = pool._slot_is_current(
                    meta.get("leased_slot", pool._slots[0]), pool._generation
                )
                trace.append(_trace_entry(label, allowed, pool, clock))
            elif label == "allows":
                trace.append(
                    _trace_entry(label, pool._circuit_allows(pool._slots[0].host), pool, clock)
                )
            elif label == "sweep":
                pool.idle_timeout = 1.0
                trace.append(_trace_entry(label, None, pool, clock))
                pool._sweep_idle()
                trace.append(("swept", _snapshot(pool, clock)))
            elif label == "health":
                pool.health()
                trace.append(_trace_entry(label, None, pool, clock))
            elif label == "close":
                pool.close()
                trace.append(_trace_entry(label, None, pool, clock))
            elif label == "closed_update":
                try:
                    pool.update_hosts([HostEntry("127.0.0.1", 7709, Family.STANDARD)])
                except BaseException as exc:
                    trace.append(_trace_entry(label, exc, pool, clock))
                else:
                    raise AssertionError("关停后的同步池竟然接受了热更新")
            else:  # pragma: no cover - 脚本写错时自曝
                raise AssertionError(f"未知事件 {label!r}")
        return trace, meta
    finally:
        sync_module.time = original
        pool.close()


async def _drive_async(events: list[tuple[str, Any]]) -> list[tuple[Any, ...]]:
    pool = async_module.AsyncConnectionPool(
        [HostEntry("127.0.0.1", 7709, Family.STANDARD)],
        slots_per_host=2,
        handshake=False,
        heartbeat_interval=0,
        idle_timeout=0,  # 同上：两侧都只在脚本的 sweep 步显式打开
    )
    clock = _ScriptedClock()
    original = async_module.time
    async_module.time = clock
    meta: dict[str, Any] = {}
    trace: list[tuple[Any, ...]] = []
    try:
        for label, payload in events:
            if label == "advance":
                clock.advance(payload)
                continue
            if label == "fail":
                exc: BaseException = (
                    ConnectionFailed("连接被拒绝") if payload == "conn" else _BizFailure("交换超时")
                )
                await pool._mark_failure(pool._slots[0], exc, generation=pool._generation)
                trace.append(_trace_entry(label, exc, pool, clock))
            elif label == "success":
                await pool._mark_success(pool._slots[0], generation=pool._generation)
                trace.append(_trace_entry(label, None, pool, clock))
            elif label == "inject":
                for slot in pool._slots:
                    slot.conn = _AsyncConn()
                trace.append(_trace_entry(label, None, pool, clock))
            elif label == "lease":
                slot = pool._slots[0]
                conn, generation = await pool._acquire_lease(slot)
                meta["leased_slot"] = slot
                meta["leased_conn"] = conn
                trace.append(_trace_entry(label, generation, pool, clock))
            elif label == "release":
                await pool._release_lease(meta["leased_slot"], meta["leased_conn"])
                trace.append(_trace_entry(label, None, pool, clock))
            elif label == "update":
                await pool.update_hosts([HostEntry("127.0.0.1", 7709, Family.STANDARD)])
                trace.append(_trace_entry(label, None, pool, clock))
            elif label == "current":
                allowed = await pool._slot_is_current(
                    meta.get("leased_slot", pool._slots[0]), pool._generation
                )
                trace.append(_trace_entry(label, allowed, pool, clock))
            elif label == "allows":
                allowed = await pool._circuit_allows(pool._slots[0].host)
                trace.append(_trace_entry(label, allowed, pool, clock))
            elif label == "sweep":
                pool.idle_timeout = 1.0
                trace.append(_trace_entry(label, None, pool, clock))
                await pool._sweep_idle()
                trace.append(("swept", _snapshot(pool, clock)))
            elif label == "health":
                pool.health()
                trace.append(_trace_entry(label, None, pool, clock))
            elif label == "close":
                await pool.close()
                trace.append(_trace_entry(label, None, pool, clock))
            elif label == "closed_update":
                try:
                    await pool.update_hosts([HostEntry("127.0.0.1", 7709, Family.STANDARD)])
                except BaseException as exc:
                    trace.append(_trace_entry(label, exc, pool, clock))
                else:
                    raise AssertionError("关停后的异步池竟然接受了热更新")
            else:  # pragma: no cover - 脚本写错时自曝
                raise AssertionError(f"未知事件 {label!r}")
        return trace
    finally:
        async_module.time = original
        await pool.close()


def test_sync_and_async_state_transitions_are_identical() -> None:
    """同一串故障/代际/租约/清扫事件，两张链的运行期轨迹必须逐项相等。"""
    events = _events()
    sync_trace, _ = _drive_sync(events)
    async_trace = asyncio.run(_drive_async(events))
    assert len(sync_trace) == len(async_trace) > 15, "轨迹过短，对拍自身失效"
    diffs = [
        (index, left, right)
        for index, (left, right) in enumerate(zip(sync_trace, async_trace, strict=True))
        if left != right
    ]
    assert diffs == [], f"同步池与异步池的行为矩阵从第 {diffs[0][0]} 步开始分叉：{diffs[:2]}"


def _snapshots(trace: list[tuple[Any, ...]]) -> dict[str, list[dict[str, Any]]]:
    """按事件标签收拢快照，避免依赖 trace 与快照下标的一一对应。"""
    out: dict[str, list[dict[str, Any]]] = {}
    for effect, snapshot in trace:
        key = effect[0] if isinstance(effect, tuple) else str(effect)
        out.setdefault(key, []).append(snapshot)
    return out


def test_the_matrix_actually_walks_lease_retirement_and_sweep() -> None:
    """脚本必须真的走到「在飞退役 → 归还排空」与「空闲回收」，否则两侧不动也算相等。"""
    trace, _ = _drive_sync(_events())
    by_event = _snapshots(trace)

    assert len(by_event["update"]) == 1
    assert len(by_event["update"][0]["retired"]) >= 1, "热更新没有产生退役槽位，租约分支没走到"
    assert len(by_event["release"][0]["retired"]) == 0, "租约归还后排空退役表没有发生"

    before = by_event["sweep"][-1]
    after = by_event["swept"][-1]
    assert any(slot[5] for slot in before["slots"]), "清扫前没有在线连接，判据空转"
    assert not any(slot[5] for slot in after["slots"]), "空闲连接没有被回收"


@pytest.mark.parametrize(
    "pool_cls",
    [sync_module.ConnectionPool, async_module.AsyncConnectionPool],
    ids=["sync", "async"],
)
def test_both_stacks_share_the_sweep_and_circuit_primitives(pool_cls: Any) -> None:
    """判据不空转的第二道保险：两侧都必须真的提供脚本用到的同一组原语。"""
    for name in (
        "_mark_failure",
        "_mark_success",
        "_circuit_allows",
        "_acquire_lease",
        "_release_lease",
        "_slot_is_current",
        "_sweep_idle",
        "update_hosts",
        "health",
        "close",
    ):
        assert callable(getattr(pool_cls, name, None)), (
            f"{pool_cls.__name__} 缺少行为矩阵原语 {name}"
        )
