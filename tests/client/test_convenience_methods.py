# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""Client 一等公民便捷方法：存在性、签名镜像、只翻译为 call() 不新增内核路径。"""

from __future__ import annotations

import inspect

import pytest

from atst import AsyncClient, Client

pytestmark = pytest.mark.unit

_CONVENIENCE = (
    "adjusted_bars",
    "capital_changes",
    "finance",
    "f10",
    "ex_bars",
    "goods_bars",
    "mac_quotes",
)


def test_convenience_methods_exist_on_both_clients() -> None:
    for name in _CONVENIENCE:
        assert callable(getattr(Client, name, None)), name
        assert callable(getattr(AsyncClient, name, None)), name


def test_async_methods_are_coroutines() -> None:
    for name in _CONVENIENCE:
        assert inspect.iscoroutinefunction(getattr(AsyncClient, name)), name


def test_methods_delegate_to_call_only() -> None:
    """便捷方法体只调用 self.call，不得出现 execute/运行时直连。"""
    source = inspect.getsource(Client)
    for name in _CONVENIENCE:
        method = inspect.getsource(getattr(Client, name))
        assert "self.call(" in method, name
        assert "self.execute(" not in method, name
        assert "runtime" not in method, name
    assert source


def test_adjusted_bars_maps_adjust_to_method() -> None:
    captured: dict[str, object] = {}
    client = Client()

    def fake_call(self: Client, capability: str, *args: object, **kwargs: object) -> object:
        captured["capability"] = capability
        captured["kwargs"] = kwargs
        return None

    original = Client.call
    Client.call = fake_call  # type: ignore[method-assign]
    try:
        client.adjusted_bars("sh600519", adjust="hfq", count=5)
    finally:
        Client.call = original  # type: ignore[method-assign]
    assert captured["capability"] == "adjusted_bars"
    assert captured["kwargs"]["method"] == "hfq"


#: 六个核心便捷方法：``provider="auto"`` 必须进入同一个候选编排入口。
_AUTO_ROUTES: tuple[tuple[str, tuple[object, ...]], ...] = (
    ("quotes", ("sh600519",)),
    ("bars", ("sh600519",)),
    ("snapshot", ("sh600519",)),
    ("minute", ("sh600519",)),
    ("trades", ("sh600519",)),
    ("security_count", ()),
    ("security_list", ()),
)


def test_core_methods_share_the_auto_entry() -> None:
    """P1-7：``auto`` 不是 quotes/bars 的专属语义。

    这六个方法过去分两套实现：quotes/bars 走 ``Client.execute``（于是
    ``provider='auto'`` 会遍历候选），snapshot/minute/trades/security_* 直接
    委托 ``runtime.<method>``（``auto`` 被当成普通 provider 名）。判据钉住
    「同名配置在任一方法上行为一致」。
    """
    client = Client()
    seen: list[tuple[str, str | None]] = []
    original = Client.execute

    def spy(self: Client, spec: object) -> object:
        seen.append((spec.capability, spec.provider))  # type: ignore[attr-defined]
        return None

    Client.execute = spy  # type: ignore[method-assign]
    try:
        for name, args in _AUTO_ROUTES:
            getattr(client, name)(*args, provider="auto")
    finally:
        Client.execute = original  # type: ignore[method-assign]
    assert seen == [(name, "auto") for name, _ in _AUTO_ROUTES]
