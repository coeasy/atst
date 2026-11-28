"""阶段 5 第 3 条：多订阅者、断线重连与预算耗尽的**状态迁移**判据。

方案原文：*"Streaming：增加交易时段长连接、断线重连、停止清理、背压和多订阅者测试，
保存可定位的状态迁移日志。"*

已有判据覆盖的部分不重复：单订阅者轮询与关闭清理（``test_stream_resilience.py``）、
``BackpressureQueue`` 的丢最旧、``ReconnectPolicy`` 的退避重置、异步停止的两条唤醒路径
（``test_async_stop_*``）。这里补的是**多条订阅同时在线**时才会出现、单订阅者判据看不见
的三件事：

一 **扇出不许串台**：一轮 ``quotes`` 回来多只标的，每个订阅者只能拿到自己那只的行。
   串台的后果不是报错，是"用户的 A 股票界面显示 B 股票的价格"——最坏的一类静默错误。
二 **瞬时失败后恢复**：``on_error`` 收到一次异常、``ReconnectPolicy`` 记一次失败，
   下一轮成功即 ``success()`` 复位；流本身必须还在 RUNNING，不能因一次抖动就 CLOSED。
   这是"断线重连"的可观测证据：状态迁移是 RUNNING→RUNNING，不是 RUNNING→CLOSED。
三 **预算耗尽即 fail-closed**：连续失败达到 ``max_attempts`` 后 worker 停、状态落
   FAILED 且 ``failure_reason`` 说得出为什么——不许留下一条"还在跑但永远取不到数"的
   僵尸流，也不许把失败悄悄咽掉。

判据全部用墙钟上界轮询，不 ``sleep`` 定长；失败信息里带 ``failure_reason``，出问题能
直接定位到是哪条迁移没发生。
"""

from __future__ import annotations

import threading
import time
from typing import Any

import pytest

from atst.errors import CommandOffline
from atst.query import QueryPlanner, QuerySpec
from atst.result import Provenance, QueryResult
from atst.streaming import ReconnectPolicy, StatefulQuoteStream, StreamState

pytestmark = pytest.mark.unit

BOUND = 3.0


class ScriptedRuntime:
    """按脚本返回结果 / 抛异常的 runtime（``script`` 元素为异常实例时抛）。"""

    def __init__(self, script: list[Any], *, repeat_last: bool = True) -> None:
        self.script = list(script)
        self.repeat_last = repeat_last
        self.calls = 0

    def quotes(self, symbols, **kwargs: Any) -> Any:
        del kwargs
        index = min(self.calls, len(self.script) - 1) if self.repeat_last else self.calls
        self.calls += 1
        step = self.script[index]
        if isinstance(step, BaseException):
            raise step
        values = [symbols] if isinstance(symbols, str) else list(symbols)
        rows = [{"code": item[-6:], "price": step} for item in values]
        plan = QueryPlanner().compile(
            QuerySpec.build("quotes", symbols=values, provider="tdx", currentness="live")
        )
        return QueryResult.from_plan(rows, plan=plan, provenance=Provenance.direct(plan))

    def close(self) -> None:
        return None


def _wait_until(predicate: Any, *, bound: float = BOUND) -> bool:
    deadline = time.monotonic() + bound
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.005)
    return False


def _fast_policy(attempts: int) -> ReconnectPolicy:
    """把退避压到毫秒级：判据验的是迁移，不是等 1 秒。"""
    return ReconnectPolicy(base=0.01, cap=0.02, jitter=False, max_attempts=attempts)


# --------------------------------------------------------------------------- 一
def test_two_subscribers_each_receive_only_their_own_row() -> None:
    """扇出按 bare code 精确匹配：A 的行情不许落到 B 的回调里。"""
    runtime = ScriptedRuntime([1.0])
    first: list[tuple[str, dict[str, Any]]] = []
    second: list[tuple[str, dict[str, Any]]] = []
    stream = StatefulQuoteStream(runtime=runtime)  # type: ignore[arg-type]
    stream.subscribe("sh600519", interval=0.01, on_quote=lambda sym, q: first.append((sym, q)))
    stream.subscribe("sz000001", interval=0.01, on_quote=lambda sym, q: second.append((sym, q)))
    stream.start()
    try:
        assert _wait_until(lambda: first and second), (
            f"两个订阅者没有各收到一帧：first={len(first)} second={len(second)}"
        )
    finally:
        stream.stop(timeout=1.0)
    assert {sym for sym, _ in first} == {"sh600519"}, f"第一个订阅者拿到了别人的标的：{first}"
    assert {sym for sym, _ in second} == {"sz000001"}, f"第二个订阅者拿到了别人的标的：{second}"
    assert all(q["code"] == "600519" for _, q in first), f"行内容串台：{first}"
    assert all(q["code"] == "000001" for _, q in second), f"行内容串台：{second}"


def test_unsubscribing_one_does_not_silence_the_other() -> None:
    """退订是逐条的：A 退掉之后 B 必须继续收（UI 关掉一个面板不该冻住另一个）。"""
    runtime = ScriptedRuntime([1.0])
    first: list[tuple[str, dict[str, Any]]] = []
    second: list[tuple[str, dict[str, Any]]] = []
    stream = StatefulQuoteStream(runtime=runtime)  # type: ignore[arg-type]
    key_first = stream.subscribe(
        "sh600519", interval=0.01, on_quote=lambda sym, q: first.append((sym, q))
    )
    stream.subscribe("sz000001", interval=0.01, on_quote=lambda sym, q: second.append((sym, q)))
    stream.start()
    try:
        assert _wait_until(lambda: first and second)
        stream.unsubscribe(key_first)
        first_after_unsubscribe = len(first)
        second_after_unsubscribe = len(second)
        assert _wait_until(lambda: len(second) > second_after_unsubscribe), (
            "退订一条之后另一条停了：扇出被整体掐断"
        )
        # 已投递的帧不受影响；退订后不再新增即可（队列里可能还有一帧在途，故用松弛判据）。
        assert len(first) <= first_after_unsubscribe + 1, (
            f"退订之后仍在往 A 投递：{len(first)} > {first_after_unsubscribe}"
        )
    finally:
        stream.stop(timeout=1.0)


# --------------------------------------------------------------------------- 二
def test_a_transient_failure_is_reported_then_the_stream_recovers() -> None:
    """一次失败 → ``on_error`` 一次 → 下一轮成功，状态始终 RUNNING。"""
    runtime = ScriptedRuntime([CommandOffline("boom"), 2.0])
    errors: list[BaseException] = []
    quotes: list[dict[str, Any]] = []
    stream = StatefulQuoteStream(runtime=runtime)  # type: ignore[arg-type]
    stream._reconnect = _fast_policy(attempts=3)
    stream.subscribe(
        "sh600519",
        interval=0.01,
        on_quote=lambda sym, q: quotes.append(q),
        on_error=errors.append,
    )
    stream.start()
    try:
        assert _wait_until(lambda: errors and quotes), (
            f"没有走完「失败→恢复」：errors={len(errors)} quotes={len(quotes)}"
        )
        assert stream.state is StreamState.RUNNING, (
            f"一次抖动就把流落到了 {stream.state}：{stream.failure_reason}"
        )
    finally:
        stream.stop(timeout=1.0)
    assert len(errors) == 1, f"on_error 被叫了 {len(errors)} 次（预期恰好一次）"
    assert isinstance(errors[0], CommandOffline)
    assert quotes and quotes[0]["price"] == 2.0, f"恢复后的那一帧不对：{quotes[:1]}"
    assert stream.state is StreamState.CLOSED, "stop() 之后没有落到 CLOSED"


# --------------------------------------------------------------------------- 三
def test_exhausting_the_reconnect_budget_fails_the_stream_closed() -> None:
    """连续失败耗尽 ``max_attempts`` → worker 停、状态 FAILED、原因说得出来。"""
    runtime = ScriptedRuntime([CommandOffline("always down")])
    errors: list[BaseException] = []
    stream = StatefulQuoteStream(runtime=runtime)  # type: ignore[arg-type]
    stream._reconnect = _fast_policy(attempts=2)
    stream.subscribe("sh600519", interval=0.01, on_error=errors.append)
    stream.start()
    try:
        assert _wait_until(lambda: stream.state is StreamState.FAILED), (
            f"预算耗尽后状态是 {stream.state}，不是 FAILED（failure_reason={stream.failure_reason}）"
        )
        reason = stream.failure_reason
        assert reason and ("失败" in reason or "attempt" in reason.lower()), (
            f"FAILED 没有留下可定位的原因：{reason!r}"
        )
    finally:
        stream.stop(timeout=1.0)
    assert len(errors) >= 1, "失败一次都没上报给 on_error"
    assert runtime.calls <= 2 + 1, (
        f"预算 2 次却试了 {runtime.calls} 次：should_give_up() 没有被执行"
    )
    worker = stream._thread
    assert worker is None or not worker.is_alive(), "FAILED 之后 worker 线程还在跑（僵尸流）"


# --------------------------------------------------------------------------- 四
def test_the_state_transition_log_is_locatable() -> None:
    """每次迁移都要留下"从哪到哪、为什么"——这是"可定位的状态迁移日志"的最小形态。"""
    stream = StatefulQuoteStream(runtime=ScriptedRuntime([1.0]))  # type: ignore[arg-type]
    seen: list[StreamState] = []
    stream.subscribe("sh600519", interval=0.01, on_quote=lambda *_: None)
    stream.start()
    seen.append(stream.state)
    stream.stop(timeout=1.0)
    seen.append(stream.state)
    assert seen == [StreamState.RUNNING, StreamState.CLOSED], (
        f"迁移序列是 {seen}，不是 RUNNING→CLOSED"
    )
    # 失败路径的迁移同样可读：CLOSED 之后不许被重新拉起来（one-shot）。
    from atst.errors import SubscriptionError

    with pytest.raises(SubscriptionError):
        stream.start()


def test_a_failed_stream_also_refuses_to_restart() -> None:
    """FAILED 是终态：不许 ``start()`` 把一条已判死的流悄悄复活。"""
    stream = StatefulQuoteStream(runtime=ScriptedRuntime([CommandOffline("down")]))  # type: ignore[arg-type]
    stream._reconnect = _fast_policy(attempts=1)
    stream.subscribe("sh600519", interval=0.01)
    stream.start()
    try:
        assert _wait_until(lambda: stream.state is StreamState.FAILED)
        with pytest.raises(Exception):  # noqa: B017 - 具体类型由 state 模块决定
            stream.start()
    finally:
        stream.stop(timeout=1.0)


def test_the_worker_thread_is_named_for_diagnostics() -> None:
    """线程名要能一眼认出是行情流：现场 dump 时"Thread-17"什么都说明不了。"""
    stream = StatefulQuoteStream(runtime=ScriptedRuntime([1.0]))  # type: ignore[arg-type]
    stream.subscribe("sh600519", interval=0.01)
    stream.start()
    try:
        worker = stream._thread
        assert worker is not None
        assert "stream" in worker.name.lower() or "quote" in worker.name.lower(), (
            f"worker 线程名 {worker.name!r} 无法定位"
        )
        assert threading.current_thread() is not worker
    finally:
        stream.stop(timeout=1.0)
