# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""启动审计必须能看见 ``meta.method`` 与实现类的分叉（2026-12 复审 A3）。

过去 ``audit_runtime`` 只校验 ``DirectProviderExecutor`` 的方法存在性：
``WebQuoteSession`` 上少一个方法、``web_adapter`` factory 上拼错一个方法名，
都要等一次真实请求才炸 ``AttributeError``。这里钉住三条：

1. 真实注册表能通过；
2. ``implementation_for`` 抛 ``AttributeError`` 时被汇总成 ``(key, 原因)``；
3. ``web_adapter`` 的 factory 类缺方法时同样被看见。
"""

from __future__ import annotations

import pytest

from atst.providers import MIGRATED_BINDINGS
from atst.providers.registry import CapabilityBinding
from atst.runtime import audit
from atst.runtime.capability_contract import implementation_for


@pytest.fixture(autouse=True)
def _clear_audit_cache() -> None:
    """``audit_runtime`` 带 ``lru_cache(maxsize=1)``，跨用例复用会把错误分支饿死。

    补这组判据时正是被它绊住：前一条用例先跑通了真实注册表，后面的
    ``pytest.raises`` 拿到的是缓存里的成功报告，于是「DID NOT RAISE」。
    """
    audit.audit_runtime.cache_clear()
    yield
    audit.audit_runtime.cache_clear()


def test_real_registry_passes() -> None:
    assert audit._missing_implementations(implementation_for) == []
    assert audit.audit_runtime().bindings > 0


def test_missing_session_method_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    broken = CapabilityBinding(
        capability="demo_missing",
        provider="sina",
        channel="catalog",
        backend="web_session",
        method="no_such_method",
        source="sina",
    )
    monkeypatch.setattr("atst.providers.MIGRATED_BINDINGS", (broken,))

    def fake_impl(provider: str, channel: str, capability: str) -> object:
        raise AttributeError("WebQuoteSession has no attribute 'no_such_method'")

    found = audit._missing_implementations(fake_impl)
    assert [item[0] for item in found] == [("sina", "catalog", "demo_missing")]
    assert "no_such_method" in found[0][1]


def test_missing_web_adapter_method_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    broken = CapabilityBinding(
        capability="demo_adapter",
        provider="tencent",
        channel="catalog",
        backend="web_adapter",
        method="definitely_missing",
        factory="atst.sources.tencent.adapters:MinuteSource",
    )
    monkeypatch.setattr("atst.providers.MIGRATED_BINDINGS", (broken,))

    found = audit._missing_implementations(lambda *args: None)
    assert [item[0] for item in found] == [("tencent", "catalog", "demo_adapter")]
    assert "definitely_missing" in found[0][1]


def test_unresolvable_factory_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    broken = CapabilityBinding(
        capability="demo_factory",
        provider="tencent",
        channel="catalog",
        backend="web_adapter",
        method="fetch_bars",
        factory="atst.sources.nowhere:NoSuchClass",
    )
    monkeypatch.setattr("atst.providers.MIGRATED_BINDINGS", (broken,))

    found = audit._missing_implementations(lambda *args: None)
    assert found and "factory" in found[0][1]


def test_real_registry_bindings_are_unique() -> None:
    keys = [item.key for item in MIGRATED_BINDINGS]
    assert len(keys) == len(set(keys))


def test_audit_runtime_raises_on_broken_direct_executor(monkeypatch: pytest.MonkeyPatch) -> None:
    """`DIRECT_BINDINGS` 指向 `DirectProviderExecutor` 上不存在的方法时启动即红。

    这条分支此前没有判据：`audit_runtime` 的 `missing` 汇总写了、`raise` 也写了，
    但没有任何测试真的把一条坏绑定喂进去，于是「拼错名字启动即红」这句话没有证据。
    """

    class _Broken:
        executor_name = "definitely_not_a_method"
        key = ("demo", "catalog", "demo_broken")

    monkeypatch.setattr("atst.runtime.bindings.audit_direct_bindings", lambda: (_Broken(),))
    with pytest.raises(RuntimeError, match="不存在的方法"):
        audit.audit_runtime()


def test_audit_runtime_raises_on_missing_implementation(monkeypatch: pytest.MonkeyPatch) -> None:
    """`_missing_implementations` 报出分叉时，`audit_runtime` 必须把它变成启动失败。

    上一组判据只验了「能看见」，这一条验「看见之后会炸」——否则审计报告可以一边
    列出缺失项、一边让进程正常启动。
    """
    monkeypatch.setattr(
        audit, "_missing_implementations", lambda _impl: [(("sina", "catalog", "x"), "缺方法")]
    )
    with pytest.raises(RuntimeError, match="实现方法不存在"):
        audit.audit_runtime()


def test_non_production_session_stub_is_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    """执行缝上的 `WebQuoteSession` 替身不该被审计误报成「缺方法」。

    `tests/architecture/test_dispatch_targets.py` 会 patch 这个符号来观察注入参数；
    审计只量生产类（源码文件在 `sources/session.py`），替身直接跳过。
    """

    class _StubSession:
        pass

    monkeypatch.setattr("atst.sources.session.WebQuoteSession", _StubSession)
    monkeypatch.setattr(audit, "_is_production_session", lambda _cls: False)

    assert audit._missing_implementations(implementation_for) == []
