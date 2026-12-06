# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""显式聚合（无自有传输；能力名里的 provider 指“取原始数据的那条腿”）——Provider 声明（v2 注册表收敛）。

本模块是 ``derived`` 的**唯一声明处**：channel/capability 归属（``SPEC``）、
channel→adapter 绑定（``CHANNEL_ADAPTERS``）、能力→实现的显式绑定（``BINDINGS``）。

P1-4（B5）：catalog 能力在 ``_CATALOG_CAPABILITIES`` 一张能力名表里登记一次，
``SPEC`` 的 channel capabilities 与 ``BINDINGS`` 的逐条绑定都由同一张表派生——
不再用同一个 6 行模板手抄 110 遍。catalog 能力是同一形状的 web 代理
（backend=web_session / method=能力名），**出数源按厂商分组登记**在
``_UPSTREAM_GROUPS``（复审 A1/D3：过去一律写死 ``source="sina"``，实测 117 条里
只有 5 条真走新浪）。声明期校验一个不少：``providers/_aggregate_bindings`` 仍拒绝
重复三元组并强制 web_session 显式登记来源，``_validate_channel_declarations`` 与
``audit_runtime`` 三方对账照常，``_UPSTREAM_GROUPS`` 的覆盖断言在 import 期报缺。
新增 catalog 能力 = 能力名表加一个名字 + 分组表加一个名字；非 catalog 能力
（composed 编排的三条）各是一条显式绑定，不走生成循环——它们的形状与 catalog
不同，硬塞进同一张表才是第二份口径。
"""

from __future__ import annotations

from collections.abc import Collection, Mapping

from .registry import CapabilityBinding, ProviderSpec, _c

#: catalog 能力名表（唯一登记处，P1-4/B5）：``SPEC`` 与 ``BINDINGS`` 由它派生。
#: 顺序即重写前声明顺序（字典序），保证文档生成与注册表输出逐字节不变。
_CATALOG_CAPABILITIES: tuple[str, ...] = (
    "all_market",
    "announcements",
    "balance_sheet",
    "big_order_flow",
    "block_trades",
    "bond_all_base_info",
    "bond_base_info",
    "bond_history_bill",
    "bond_kline",
    "bond_realtime",
    "bond_today_bill",
    "bond_trades",
    "breaking_news",
    "cash_flow",
    "chip_distribution",
    "chip_distributions",
    "concept_index",
    "concept_members",
    "convertible_bonds",
    "dc_query",
    "dividend_history",
    "earnings_preview",
    "executive_holds",
    "fin_report",
    "financial_abstract",
    "forecast",
    "free_holders",
    "fund_asset_allocation",
    "fund_base_info",
    "fund_base_info_multi",
    "fund_companies",
    "fund_company_archives",
    "fund_company_base_info",
    "fund_company_funds",
    "fund_company_scale",
    "fund_detail",
    "fund_estimate",
    "fund_flow",
    "fund_flow_history",
    "fund_holdings",
    "fund_industry_distribution",
    "fund_list",
    "fund_manager",
    "fund_manager_eval",
    "fund_manager_list",
    "fund_manager_profile",
    "fund_manager_style",
    "fund_manager_yield",
    "fund_nav_history",
    "fund_nav_history_mob",
    "fund_period_change",
    "fund_public_dates",
    "fund_rank",
    "fund_rank_trend",
    "fund_rating",
    "fund_search",
    "fund_snapshot",
    "fund_yield_curve",
    "futures_base_info",
    "futures_kline",
    "futures_realtime",
    "futures_trades",
    "history",
    "hk_announcements",
    "hk_quotes",
    "holder_changes",
    "holder_num",
    "hot_boards",
    "hot_rank",
    "income_sheet",
    "index",
    "index_constituents",
    "industry_index",
    "ipo_calendar",
    "ipo_review",
    "klines",
    "limit_pool",
    "limit_up_ladder",
    "longhu",
    "macro_cpi",
    "macro_gdp",
    "macro_ppi",
    "margin",
    "market_breadth",
    "news",
    "news_financial",
    "northbound",
    "northbound_hold",
    "notices",
    "options_list",
    "options_snapshot",
    "options_trends",
    "org_profile",
    "org_profiles",
    "performance",
    "profile",
    "rank",
    "rating_consensus",
    "rating_forecast",
    "reports",
    "research_reports",
    "research_visits",
    "rights_issue",
    "sector_flow",
    "shareholder_changes",
    "shareholders",
    "sina_board_fund_flow",
    "sina_fund_flow",
    "stock_all_performance",
    "stock_base_info",
    "stock_changes",
    "stock_report_dates",
    "stock_valuation",
    "theme_attribution",
    "top_holders",
    "unlock_stocks",
    "unlocks",
)

#: catalog 能力的**真实出数源**（按厂商分组，唯一登记处）。
#:
#: 复审 A1/D3：这些能力过去一律登记 ``source="sina"``——一条谁都没验证过的模板
#: 默认值。实测（``tests/sources/test_provenance_truthfulness.py`` 拦截
#: ``HttpClient`` 记录 host）117 条 catalog 绑定里只有 5 条真走新浪，其余走东财
#: datacenter / 天天基金 / 同花顺 / 华尔街见闻 / 巨潮。``source`` 是
#: ``Provenance.upstream`` 的唯一来源，登记错等于给用户发一张"数据来自新浪"的
#: 假通行证，量纲（``_scale``）也跟着对错源解释。
#:
#: 分组而不是逐条 ``source=`` 写，是因为这里只登记"哪家给的数"这一件真差异；
#: 同一家的能力形状完全相同。新增 catalog 能力必须在本表登记一次——下面
#: :data:`_CATALOG_UPSTREAMS` 的覆盖断言会在 import 期当场报缺，不给默认值。
_UPSTREAM_GROUPS: dict[str, tuple[str, ...]] = {
    "eastmoney": (
        "announcements",
        "balance_sheet",
        "big_order_flow",
        "block_trades",
        "bond_all_base_info",
        "bond_base_info",
        "bond_history_bill",
        "bond_kline",
        "bond_realtime",
        "bond_today_bill",
        "bond_trades",
        "cash_flow",
        "chip_distribution",
        "chip_distributions",
        "concept_index",
        "convertible_bonds",
        "dc_query",
        "dividend_history",
        "earnings_preview",
        "executive_holds",
        "fin_report",
        "financial_abstract",
        "forecast",
        "free_holders",
        "fund_asset_allocation",
        "fund_base_info",
        "fund_base_info_multi",
        "fund_companies",
        "fund_company_archives",
        "fund_company_base_info",
        "fund_company_funds",
        "fund_company_scale",
        "fund_detail",
        "fund_estimate",
        "fund_flow",
        "fund_flow_history",
        "fund_holdings",
        "fund_industry_distribution",
        "fund_list",
        "fund_manager",
        "fund_manager_eval",
        "fund_manager_list",
        "fund_manager_profile",
        "fund_manager_style",
        "fund_manager_yield",
        "fund_nav_history",
        "fund_nav_history_mob",
        "fund_period_change",
        "fund_public_dates",
        "fund_rank",
        "fund_rank_trend",
        "fund_rating",
        "fund_search",
        "fund_snapshot",
        "fund_yield_curve",
        "futures_base_info",
        "futures_kline",
        "futures_realtime",
        "futures_trades",
        "history",
        "holder_changes",
        "holder_num",
        "hot_boards",
        "hot_rank",
        "income_sheet",
        "index_constituents",
        "industry_index",
        "ipo_calendar",
        "ipo_review",
        "limit_pool",
        "limit_up_ladder",
        "longhu",
        "macro_cpi",
        "macro_gdp",
        "macro_ppi",
        "margin",
        "market_breadth",
        "news_financial",
        "northbound",
        "northbound_hold",
        "notices",
        "options_list",
        "options_snapshot",
        "options_trends",
        "org_profile",
        "org_profiles",
        "performance",
        "profile",
        "rank",
        "rating_consensus",
        "rating_forecast",
        "reports",
        "research_reports",
        "research_visits",
        "rights_issue",
        "sector_flow",
        "shareholder_changes",
        "shareholders",
        "stock_all_performance",
        "stock_base_info",
        "stock_changes",
        "stock_report_dates",
        "stock_valuation",
        "top_holders",
        "unlock_stocks",
        "unlocks",
    ),
    "tencent": ("hk_quotes", "klines"),
    "ths": ("concept_members", "theme_attribution"),
    "wallstreet": ("breaking_news",),
    "cninfo": ("hk_announcements",),
    "sina": ("all_market", "index", "news", "sina_board_fund_flow", "sina_fund_flow"),
}

#: 能力 → 真实出数源（由分组表拍平）。
_CATALOG_UPSTREAMS: dict[str, str] = {
    capability: vendor
    for vendor, capabilities in _UPSTREAM_GROUPS.items()
    for capability in capabilities
}


def _assert_upstream_coverage(capabilities: Collection[str], upstreams: Mapping[str, str]) -> None:
    """登记覆盖断言：漏登记或多登记都当场炸，不留"没登记就默认新浪"的兜底。

    抽成函数是为了让这条判据**可测**——此前它只以 import 期 `if` 的形式存在，
    `raise` 那一行永远拿不到覆盖率，也就没有任何测试证明"漏登记会在 import 期报错"
    这句话是真的（`tests/sources/test_provenance_truthfulness.py` 里只测了真值，
    没测这条守卫本身）。现在 import 期照旧调用它，行为不变。
    """
    unregistered = set(capabilities) - set(upstreams)
    ghost = set(upstreams) - set(capabilities)
    if unregistered or ghost:
        raise RuntimeError(
            "_UPSTREAM_GROUPS 与 _CATALOG_CAPABILITIES 不一致："
            f"缺登记={sorted(unregistered)} 多登记={sorted(ghost)}"
        )


_assert_upstream_coverage(_CATALOG_CAPABILITIES, _CATALOG_UPSTREAMS)

#: catalog 能力的绑定由能力名表生成（P1-4/B5）：同一形状，仅能力名与出数源变化。
_CATALOG_BINDINGS: tuple[CapabilityBinding, ...] = tuple(
    CapabilityBinding(
        capability=capability,
        provider="derived",
        channel="catalog",
        backend="web_session",
        method=capability,
        source=_CATALOG_UPSTREAMS[capability],
    )
    for capability in _CATALOG_CAPABILITIES
)

SPEC = ProviderSpec(
    id="derived",
    channels=(
        _c("catalog", *_CATALOG_CAPABILITIES),
        _c("adjustment", "adjusted_bars"),
        _c("sync", "sync_daily"),
        _c("enriched", "daily_enriched"),
    ),
)

CHANNEL_ADAPTERS: dict[str, tuple[str, str]] = {}
EXPLICIT_CHANNELS: frozenset[str] = frozenset()
DIRECT_CHANNELS: frozenset[str] = frozenset()
#: 复合 Provider 没有自有传输：仅统一 QuerySpec 路径可达，无 channel adapter。
CHANNEL_API_EXEMPT = True

DEFAULT_CAPABILITIES: tuple[str, ...] = ("all_market", "hk_quotes", "history")
MARKET_DEFAULT_CAPABILITIES: dict[str, tuple[str, ...]] = {}

STATUS: dict[str, str] = {}

#: composed 编排能力不走生成循环：没有单一 source（真实出数源在内层查询的
#: provenance 里），形状与 catalog 的 sina 代理不同。顺序保持重写前形状：
#: adjusted_bars → catalog（字典序）→ daily_enriched → sync_daily。
BINDINGS: tuple[CapabilityBinding, ...] = (
    CapabilityBinding(
        capability="adjusted_bars",
        provider="derived",
        channel="adjustment",
        backend="composed",
        method="adjusted_bars",
    ),
    *_CATALOG_BINDINGS,
    CapabilityBinding(
        capability="daily_enriched",
        provider="derived",
        channel="enriched",
        backend="composed",
        method="daily_enriched",
    ),
    CapabilityBinding(
        capability="sync_daily",
        provider="derived",
        channel="sync",
        backend="composed",
        method="sync_daily",
    ),
)
