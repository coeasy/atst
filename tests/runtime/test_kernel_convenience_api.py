"""``UnifiedRuntime`` 的便捷方法面 + 上下文管理器：逐个走一遍。

为什么需要这个文件：阶段 2 把 ``Client`` 的六种核心方法统一到 ``self.execute`` 之后，
``UnifiedRuntime.bars/snapshot/minute/trades/security_count/security_list`` 这层**便捷
包装**在生产路径上就没人调了——逐文件覆盖率地板闸随即红了两格（``runtime/kernel.py``
0.94 < 0.96）。

地板不该因为"没人用"而下调：这层包装是 ``UnifiedRuntime`` 的公开面，它把用户参数翻译成
``QuerySpec``，翻译错了就是"能力跑到了别的命令上"。所以补的是**翻译判据**，不是拿
覆盖率数字糊过去：

* 每个方法都必须编译出**自己那个** capability（防止复制粘贴把 snapshot 写成 quotes）；
* 参数必须原样落到 ``QuerySpec``（period/count/start/adjustment/market）；
* ``provider=None`` 交给内核默认路由，显式 provider 必须传下去；
* 上下文管理器 ``with`` 退出时关掉执行器（所有权链的落点）。
"""

from __future__ import annotations

from typing import Any

import pytest

from atst.result import Provenance, QueryResult
from atst.runtime import UnifiedRuntime

pytestmark = pytest.mark.unit


class _RecordingExecutor:
    """只记录计划、返回预置数据的执行器（不碰网络）。"""

    def __init__(self) -> None:
        self.plans: list[Any] = []
        self.closed = 0

    def execute(self, plan: Any) -> QueryResult[Any]:
        self.plans.append(plan)
        return QueryResult.from_plan(
            [{"code": "600519"}],
            plan=plan,
            provenance=Provenance.direct(plan),
        )

    def close(self) -> None:
        self.closed += 1


@pytest.fixture
def kernel() -> tuple[UnifiedRuntime, _RecordingExecutor]:
    executor = _RecordingExecutor()
    return UnifiedRuntime(executor=executor), executor


def _only_plan(executor: _RecordingExecutor) -> Any:
    assert len(executor.plans) == 1, f"一次调用编译了 {len(executor.plans)} 个计划"
    return executor.plans[0]


@pytest.mark.parametrize(
    ("call", "capability"),
    [
        (lambda rt: rt.bars("sh600519"), "bars"),
        (lambda rt: rt.snapshot("sh600519"), "snapshot"),
        (lambda rt: rt.minute("sh600519"), "minute"),
        (lambda rt: rt.trades("sh600519"), "trades"),
        (lambda rt: rt.security_count(market=1), "security_count"),
        (lambda rt: rt.security_list(market=0), "security_list"),
    ],
)
def test_each_convenience_method_compiles_its_own_capability(
    kernel: tuple[UnifiedRuntime, _RecordingExecutor], call: Any, capability: str
) -> None:
    """便捷方法 → ``QuerySpec`` 的翻译必须落在自己那条能力上。"""
    runtime, executor = kernel
    result = call(runtime)
    plan = _only_plan(executor)
    assert plan.spec.capability == capability, (
        f"便捷方法把请求翻译成了 {plan.spec.capability!r}，不是 {capability!r}"
    )
    assert result.meta.capability == capability


def test_bars_forwards_every_tuning_knob(
    kernel: tuple[UnifiedRuntime, _RecordingExecutor],
) -> None:
    """``bars`` 的参数面最大：period/count/start/adjustment/currentness 一个都不许丢。"""
    runtime, executor = kernel
    runtime.bars(
        "sh600519",
        period="1min",
        count=7,
        start=3,
        adjustment="qfq",
        currentness="live",
        provider="tdx",
    )
    spec = _only_plan(executor).spec
    assert (spec.period, spec.count, spec.start) == ("1min", 7, 3)
    assert spec.adjustment == "qfq"
    assert spec.currentness == "live"
    assert spec.provider == "tdx"
    assert spec.symbols == ("sh600519",)


def test_trades_forwards_its_window(kernel: tuple[UnifiedRuntime, _RecordingExecutor]) -> None:
    runtime, executor = kernel
    runtime.trades("sh600519", start=5, count=20)
    spec = _only_plan(executor).spec
    assert (spec.start, spec.count) == (5, 20)


@pytest.mark.parametrize("method", ["security_count", "security_list"])
def test_market_lands_in_options_not_in_symbols(
    kernel: tuple[UnifiedRuntime, _RecordingExecutor], method: str
) -> None:
    """``market`` 是 ``options`` 里的参数，不是标的：写成 symbol 会去请求一只叫"1"的票。"""
    runtime, executor = kernel
    getattr(runtime, method)(market="sz")
    spec = _only_plan(executor).spec
    assert spec.options.get("market") == "sz"
    assert spec.symbols == ()


def test_an_explicit_provider_is_forwarded_and_omission_uses_the_default(
    kernel: tuple[UnifiedRuntime, _RecordingExecutor],
) -> None:
    """显式 provider 必须原样传下去；省略时由内核默认值补齐，而不是包装层自选一个。"""
    runtime, executor = kernel
    runtime.bars("sh600519", provider="sina")
    runtime.bars("sh600519")
    assert len(executor.plans) == 2
    explicit, defaulted = (plan.spec.provider for plan in executor.plans)
    assert explicit == "sina", f"显式 provider 被改写成了 {explicit!r}"
    assert defaulted and defaulted != "sina", (
        f"省略 provider 时落到了 {defaulted!r}：包装层不该自己挑源"
    )


def test_the_context_manager_closes_the_executor() -> None:
    """``with`` 是所有权链的落点：退出时执行器必须被关一次（且只关一次）。"""
    executor = _RecordingExecutor()
    with UnifiedRuntime(executor=executor) as runtime:
        assert isinstance(runtime, UnifiedRuntime)
        runtime.bars("sh600519")
    assert executor.closed == 1, f"执行器被关了 {executor.closed} 次（预期 1 次）"
