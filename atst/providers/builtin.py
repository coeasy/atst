# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""内置聚合/常量（无自有传输，仅统一 QuerySpec 路径可达）——Provider 声明（v2 注册表收敛）。

本模块是 ``builtin`` 的**唯一声明处**：channel/capability 归属（``SPEC``）、
channel→adapter 绑定（``CHANNEL_ADAPTERS``）、能力→实现的显式绑定（``BINDINGS``）。
新增能力：实现方法 + 在 ``BINDINGS`` 里登记一行；启动对账（``audit_runtime``）
与 channel 契约校验（``providers/__init__.py``）负责两侧一致。
"""

from __future__ import annotations

from .registry import CapabilityBinding, ProviderSpec, _c

#: 没有 HTTP 传输层的"源"名，与 :data:`atst.sources.sources.LOCAL_SOURCE` 同一字面量。
#:
#: 这里不 import 那个常量：``atst.sources`` 的包初始化会反向 import
#: ``atst.providers``（``sources/sources.py`` 的 preference_order），在 Provider
#: 声明期引用它就是一个环。两边取值一致由
#: ``tests/sources/test_provenance_truthfulness.py`` 的"每个绑定的 source 必须是
#: 会话层认得的源名"钉住——改名而不同步，那条判据立刻红。
_LOCAL = "builtin"

SPEC = ProviderSpec(
    id="builtin",
    channels=(_c("catalog", "dc_reports", "index_list", "trade_calendar"),),
)

CHANNEL_ADAPTERS: dict[str, tuple[str, str]] = {}
EXPLICIT_CHANNELS: frozenset[str] = frozenset()
DIRECT_CHANNELS: frozenset[str] = frozenset()
#: 复合 Provider 没有自有传输：仅统一 QuerySpec 路径可达，无 channel adapter。
CHANNEL_API_EXEMPT = True

DEFAULT_CAPABILITIES: tuple[str, ...] = ()
MARKET_DEFAULT_CAPABILITIES: dict[str, tuple[str, ...]] = {}

STATUS: dict[str, str] = {}

BINDINGS: tuple[CapabilityBinding, ...] = (
    #: 复审 A1/D3：这三条能力一个字节都不联网（``dc_reports`` 读
    #: :data:`atst.sources.corporate.VALID_REPORTS`，``index_list`` 读
    #: :data:`atst.sources.session.INDEX_SYMBOLS`，``trade_calendar`` 读进程内
    #: :class:`~atst.domain.calendar.TradingCalendar`）。过去它们随大流写
    #: ``source="sina"``，等于给"本地常量表"发了一张"数据来自新浪"的通行证。
    #: 真实溯源是 :data:`atst.sources.session.LOCAL_SOURCE`——没有上游。
    CapabilityBinding(
        capability="dc_reports",
        provider="builtin",
        channel="catalog",
        backend="web_session",
        method="dc_reports",
        source=_LOCAL,
    ),
    CapabilityBinding(
        capability="index_list",
        provider="builtin",
        channel="catalog",
        backend="web_session",
        method="index_list",
        source=_LOCAL,
    ),
    CapabilityBinding(
        capability="trade_calendar",
        provider="builtin",
        channel="catalog",
        backend="web_session",
        method="trade_calendar",
        source=_LOCAL,
    ),
)
