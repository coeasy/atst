# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""东方财富 HTTP 源（push2/datacenter 等）——Provider 声明（v2 注册表收敛）。

本模块是 ``eastmoney`` 的**唯一声明处**：channel/capability 归属（``SPEC``）、
channel→adapter 绑定（``CHANNEL_ADAPTERS``）、能力→实现的显式绑定（``BINDINGS``）。
新增能力：实现方法 + 在 ``BINDINGS`` 里登记一行；启动对账（``audit_runtime``）
与 channel 契约校验（``providers/__init__.py``）负责两侧一致。
"""

from __future__ import annotations

from ._bindings.eastmoney import BINDINGS as BINDINGS
from .registry import CapabilityBinding as CapabilityBinding
from .registry import ProviderSpec, _c

__all__ = ["BINDINGS", "SPEC", "CHANNEL_ADAPTERS", "STATUS"]

SPEC = ProviderSpec(
    id="eastmoney",
    channels=(
        _c("quote", "quotes", live=True),
        _c("kline", "bars", periods=("15min", "1min", "30min", "5min", "60min", "day")),
        _c("trends", "minute", live=True),
        _c("rank", "rank"),
        _c("fund_flow", "fund_flow"),
        _c("limit_pool", "limit_pool", live=True),
        _c("stock_changes", "stock_changes", live=True),
        _c("northbound", "northbound", live=True),
        _c("hot_rank", "hot_rank", live=True),
        _c("corporate", "corporate_action"),
        _c("longhu", "longhu"),
        _c("margin", "margin"),
        _c("index_constituents", "index_constituents"),
        _c(
            "fund",
            "fund_asset_allocation",
            "fund_base_info",
            "fund_base_info_multi",
            "fund_holdings",
            "fund_industry_distribution",
            "fund_manager",
            "fund_period_change",
            "fund_public_dates",
            "fund_rank",
        ),
        _c(
            "derivatives",
            "bond_all_base_info",
            "bond_base_info",
            "bond_history_bill",
            "bond_kline",
            "bond_realtime",
            "bond_today_bill",
            "bond_trades",
            "futures_base_info",
            "futures_kline",
            "futures_realtime",
            "futures_trades",
        ),
        _c(
            "datacenter",
            "announcements",
            "balance_sheet",
            "cash_flow",
            "dividend_history",
            "financial_abstract",
            "free_holders",
            "holder_changes",
            "holder_num",
            "income_sheet",
            "ipo_review",
            "rights_issue",
            "stock_all_performance",
            "stock_base_info",
            "stock_report_dates",
            "stock_valuation",
        ),
        _c("news", "news_financial"),
        _c("research", "research_reports", "research_visits"),
        _c("options", "options_list", "options_snapshot", "options_trends", live=True),
        _c(
            "catalog",
            "block_trade_stats",
            "board_attribution",
            "connect_deals",
            "em_board_members",
            "em_boards",
            "equity_pledge",
            "equity_structure",
            "etf_shares",
            "futures_position_rank",
            "goodwill",
            "goodwill_market",
            "history",
            "holder_num_detail",
            "index_valuation",
            "intraday",
            "macro_asset_invest",
            "macro_bond_yield",
            "macro_forex_reserve",
            "macro_industrial",
            "macro_loan",
            "macro_lpr",
            "macro_money_supply",
            "macro_pmi",
            "macro_repo_rate",
            "macro_reserve_ratio",
            "macro_retail",
            "macro_social_financing",
            "margin_daily",
            "minute_klines",
            "news_broadcast",
            "options_position_rank",
            "org_seat_trades",
            "risk_scan",
            "seo",
            "southbound_ranks",
            "st_list",
            "stock_boards",
            "suspension",
            "sw_industry",
            "sw_industry_history",
            "trading_calendar",
            "valuation_history",
        ),
    ),
)

CHANNEL_ADAPTERS: dict[str, tuple[str, str]] = {
    "catalog": ("atst.sources.session", "WebQuoteSession"),
    "datacenter": ("atst.sources.fin_report", "EastmoneyF10ReportSource"),
    "derivatives": ("atst.sources.efinance_deriv", "EastmoneyFuturesSource"),
    "fund": ("atst.sources.adapters_fund", "FundSource"),
    "fund_flow": ("atst.sources.fundflow", "EastmoneyFundFlowSource"),
    "hot_rank": ("atst.sources.hot_rank", "EastmoneyHotRankSource"),
    "index_constituents": ("atst.sources.eastmoney.adapters", "EastmoneyIndexConstituentsSource"),
    "kline": ("atst.sources.eastmoney.adapters", "EastmoneyHistoryKlineSource"),
    "limit_pool": ("atst.sources.fundflow", "EastmoneyLimitPoolSource"),
    "longhu": ("atst.sources.longhu", "EastmoneyTopListSource"),
    "margin": ("atst.sources.eastmoney.adapters", "EastmoneyMarginSource"),
    "news": ("atst.sources.news", "EastmoneyNewsSource"),
    "northbound": ("atst.sources.fundflow", "EastmoneyNorthboundSource"),
    "options": ("atst.sources.efinance_options", "EastmoneyOptionsSource"),
    "quote": ("atst.sources.eastmoney.adapters", "EastmoneySource"),
    "rank": ("atst.sources.fundflow", "EastmoneyRankSource"),
    "research": ("atst.sources.news", "EastmoneyResearchVisitSource"),
    "stock_changes": ("atst.sources.fundflow", "EastmoneyStockChangesSource"),
    "trends": ("atst.sources.ticks", "EastmoneyTrendsSource"),
}
EXPLICIT_CHANNELS: frozenset[str] = frozenset({"corporate"})
DIRECT_CHANNELS: frozenset[str] = frozenset({})
CHANNEL_API_EXEMPT = False

DEFAULT_CAPABILITIES: tuple[str, ...] = ()
MARKET_DEFAULT_CAPABILITIES: dict[str, tuple[str, ...]] = {
    "minute_klines": ("hk", "us"),
}

STATUS: dict[str, str] = {
    "block_trade_stats": "alive",
    "board_attribution": "alive",
    "connect_deals": "alive",
    "equity_pledge": "alive",
    "equity_structure": "alive",
    "etf_shares": "alive",
    "futures_position_rank": "needs_verify",
    "goodwill": "alive",
    "goodwill_market": "alive",
    "holder_num_detail": "alive",
    "index_valuation": "needs_verify",
    "macro_asset_invest": "alive",
    "macro_bond_yield": "alive",
    "macro_forex_reserve": "alive",
    "macro_industrial": "alive",
    "macro_loan": "alive",
    "macro_lpr": "alive",
    "macro_money_supply": "alive",
    "macro_pmi": "alive",
    "macro_repo_rate": "alive",
    "macro_reserve_ratio": "alive",
    "macro_retail": "alive",
    "macro_social_financing": "alive",
    "margin_daily": "alive",
    "news_broadcast": "needs_verify",
    "options_position_rank": "needs_verify",
    "org_seat_trades": "alive",
    "risk_scan": "alive",
    "seo": "alive",
    "southbound_ranks": "alive",
    "st_list": "alive",
    "suspension": "alive",
    "sw_industry": "needs_verify",
    "sw_industry_history": "needs_verify",
    "trading_calendar": "alive",
    "valuation_history": "alive",
}
