# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

# GENERATED FILE — do not edit by hand.
# Regenerate: python -m atst._typing.generate
# Source: atst.providers.schema.capability_schemas(), read from live signatures.

from typing import Any, TypedDict

class AllMarketKwargs(TypedDict, total=False):
    """``all_market`` 的 kwargs 契约（由实现签名派生）。"""

    node: str
    page_size: int
    max_pages: int

class AnnouncementsKwargs(TypedDict, total=False):
    """``announcements`` 的 kwargs 契约（由实现签名派生）。"""

    symbols: tuple[Any, ...]
    page: int
    size: int

class AuctionKwargs(TypedDict, total=False):
    """``auction`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str

class BaiduKlineKwargs(TypedDict, total=False):
    """``baidu_kline`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    period: str
    count: int
    end_time: int

class BaiduMinuteKwargs(TypedDict, total=False):
    """``baidu_minute`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str

class BaiduQuoteKwargs(TypedDict, total=False):
    """``baidu_quote`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str

class BaiduTicksKwargs(TypedDict, total=False):
    """``baidu_ticks`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    limit: int

class BaiduValuationHistoryKwargs(TypedDict, total=False):
    """``baidu_valuation_history`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    indicators: tuple[Any, ...]
    period: str

class BalanceSheetKwargs(TypedDict, total=False):
    """``balance_sheet`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    report_date: str
    size: int
    all_pages: bool
    max_pages: int
    raw: bool

class BarsKwargs(TypedDict, total=False):
    """``bars`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    policy: Any
    period: str
    count: int
    start: int
    adjustment: str
    adjust: str
    currentness: str
    strict: bool
    start_date: str
    end_date: str
    index: bool

class BigOrderFlowKwargs(TypedDict, total=False):
    """``big_order_flow`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str

class BlockQuotesKwargs(TypedDict, total=False):
    """``block_quotes`` 的 kwargs 契约（由实现签名派生）。"""

    block_type: int
    start: int

class BlockTradeStatsKwargs(TypedDict, total=False):
    """``block_trade_stats`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    size: int
    page: int
    all_pages: bool
    max_pages: int

class BlockTradesKwargs(TypedDict, total=False):
    """``block_trades`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    date: str
    size: int

class BoardAttributionKwargs(TypedDict, total=False):
    """``board_attribution`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    board_code: str
    board_name: str
    size: int
    page: int
    sort_columns: str
    sort_types: str
    all_pages: bool
    max_pages: int

class BoardListKwargs(TypedDict, total=False):
    """``board_list`` 的 kwargs 契约（由实现签名派生）。"""

    board: str

class BoardMemberKwargs(TypedDict, total=False):
    """``board_member`` 的 kwargs 契约（由实现签名派生）。"""

    node: str
    page_size: int
    max_pages: int

class BoardMembersKwargs(TypedDict, total=False):
    """``board_members`` 的 kwargs 契约（由实现签名派生）。"""

    node: str
    page_size: int
    max_pages: int

class BoardRankKwargs(TypedDict, total=False):
    """``board_rank`` 的 kwargs 契约（由实现签名派生）。"""

    board: str
    limit: int
    page: int

class BondBaseInfoKwargs(TypedDict, total=False):
    """``bond_base_info`` 的 kwargs 契约（由实现签名派生）。"""

    codes: tuple[Any, ...]

class BondHistoryBillKwargs(TypedDict, total=False):
    """``bond_history_bill`` 的 kwargs 契约（由实现签名派生）。"""

    code: str
    count: int

class BondKlineKwargs(TypedDict, total=False):
    """``bond_kline`` 的 kwargs 契约（由实现签名派生）。"""

    code: str
    period: str
    count: int
    adjust: str

class BondRealtimeKwargs(TypedDict, total=False):
    """``bond_realtime`` 的 kwargs 契约（由实现签名派生）。"""

    codes: tuple[Any, ...]

class BondTodayBillKwargs(TypedDict, total=False):
    """``bond_today_bill`` 的 kwargs 契约（由实现签名派生）。"""

    code: str

class BondTradesKwargs(TypedDict, total=False):
    """``bond_trades`` 的 kwargs 契约（由实现签名派生）。"""

    code: str
    max_count: int

class BreakingNewsKwargs(TypedDict, total=False):
    """``breaking_news`` 的 kwargs 契约（由实现签名派生）。"""

    limit: int

class CapitalChangesKwargs(TypedDict, total=False):
    """``capital_changes`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    strict: bool

class CashFlowKwargs(TypedDict, total=False):
    """``cash_flow`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    report_date: str
    size: int
    all_pages: bool
    max_pages: int
    raw: bool

class ChipDistributionKwargs(TypedDict, total=False):
    """``chip_distribution`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    days: int

class ChipDistributionsKwargs(TypedDict, total=False):
    """``chip_distributions`` 的 kwargs 契约（由实现签名派生）。"""

    symbols: tuple[Any, ...]
    days: int
    max_count: int

class ConceptIndexKwargs(TypedDict, total=False):
    """``concept_index`` 的 kwargs 契约（由实现签名派生）。"""

    index_code: str
    size: int
    page: int

class ConceptMembersKwargs(TypedDict, total=False):
    """``concept_members`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    date: str
    limit: int

class ConnectDealsKwargs(TypedDict, total=False):
    """``connect_deals`` 的 kwargs 契约（由实现签名派生）。"""

    mutual_type: str
    size: int
    page: int
    all_pages: bool
    max_pages: int

class ConvertibleBondKwargs(TypedDict, total=False):
    """``convertible_bond`` 的 kwargs 契约（由实现签名派生）。"""

    symbols: tuple[Any, ...]

class ConvertibleBondsKwargs(TypedDict, total=False):
    """``convertible_bonds`` 的 kwargs 契约（由实现签名派生）。"""

    size: int
    page: int
    sort_columns: str

class CorporateActionKwargs(TypedDict, total=False):
    """``corporate_action`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    strict: bool

class DcQueryKwargs(TypedDict, total=False):
    """``dc_query`` 的 kwargs 契约（由实现签名派生）。"""

    report: str
    symbol: str
    filters: tuple[Any, ...]
    sort_columns: str
    page: int
    size: int
    all_pages: bool
    max_pages: int

class DividendHistoryKwargs(TypedDict, total=False):
    """``dividend_history`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    page: int
    size: int

class EarningsPreviewKwargs(TypedDict, total=False):
    """``earnings_preview`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    report_date: str
    size: int
    page: int
    sort_columns: str

class EmBoardMembersKwargs(TypedDict, total=False):
    """``em_board_members`` 的 kwargs 契约（由实现签名派生）。"""

    board_code: str
    limit: int
    page: int

class EmBoardsKwargs(TypedDict, total=False):
    """``em_boards`` 的 kwargs 契约（由实现签名派生）。"""

    board: str
    limit: int
    page: int

class EquityPledgeKwargs(TypedDict, total=False):
    """``equity_pledge`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    date: str
    size: int
    page: int

class EquityStructureKwargs(TypedDict, total=False):
    """``equity_structure`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    size: int
    page: int
    all_pages: bool
    max_pages: int

class EsgHistoryKwargs(TypedDict, total=False):
    """``esg_history`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str

class EsgRatingKwargs(TypedDict, total=False):
    """``esg_rating`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str

class EsgRatingsAllKwargs(TypedDict, total=False):
    """``esg_ratings_all`` 的 kwargs 契约（由实现签名派生）。"""

    source: str
    market: str
    rating: str
    sort_column: str
    sort_order: str

class EtfSharesKwargs(TypedDict, total=False):
    """``etf_shares`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    size: int
    page: int

class ExBarsKwargs(TypedDict, total=False):
    """``ex_bars`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    period: str
    count: int
    start: int
    as_format: Any

class ExInstrumentsKwargs(TypedDict, total=False):
    """``ex_instruments`` 的 kwargs 契约（由实现签名派生）。"""

    market: int
    start: int

class ExQuotesKwargs(TypedDict, total=False):
    """``ex_quotes`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    as_format: Any

class ExecutiveHoldsKwargs(TypedDict, total=False):
    """``executive_holds`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    page: int
    size: int

class F10Kwargs(TypedDict, total=False):
    """``f10`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    filename: str
    offset: int
    length: int

class F10CatalogKwargs(TypedDict, total=False):
    """``f10_catalog`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str

class FinReportKwargs(TypedDict, total=False):
    """``fin_report`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    report: str
    report_date: str
    size: int
    all_pages: bool
    max_pages: int

class FinanceKwargs(TypedDict, total=False):
    """``finance`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    strict: bool

class FinancialAbstractKwargs(TypedDict, total=False):
    """``financial_abstract`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str

class ForecastKwargs(TypedDict, total=False):
    """``forecast`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    report_date: str
    size: int

class FreeHoldersKwargs(TypedDict, total=False):
    """``free_holders`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    size: int

class FundAssetAllocationKwargs(TypedDict, total=False):
    """``fund_asset_allocation`` 的 kwargs 契约（由实现签名派生）。"""

    code: str
    dates: tuple[Any, ...]

class FundBaseInfoKwargs(TypedDict, total=False):
    """``fund_base_info`` 的 kwargs 契约（由实现签名派生）。"""

    code: str

class FundBaseInfoMultiKwargs(TypedDict, total=False):
    """``fund_base_info_multi`` 的 kwargs 契约（由实现签名派生）。"""

    codes: tuple[Any, ...]

class FundCompanyArchivesKwargs(TypedDict, total=False):
    """``fund_company_archives`` 的 kwargs 契约（由实现签名派生）。"""

    company_id: str

class FundCompanyBaseInfoKwargs(TypedDict, total=False):
    """``fund_company_base_info`` 的 kwargs 契约（由实现签名派生）。"""

    company_id: str

class FundCompanyFundsKwargs(TypedDict, total=False):
    """``fund_company_funds`` 的 kwargs 契约（由实现签名派生）。"""

    company_id: str
    fund_type: str
    page: int
    size: int
    sort_field: str
    sort_dir: str

class FundCompanyScaleKwargs(TypedDict, total=False):
    """``fund_company_scale`` 的 kwargs 契约（由实现签名派生）。"""

    company_id: str
    page: int
    size: int

class FundDetailKwargs(TypedDict, total=False):
    """``fund_detail`` 的 kwargs 契约（由实现签名派生）。"""

    code: str

class FundEstimateKwargs(TypedDict, total=False):
    """``fund_estimate`` 的 kwargs 契约（由实现签名派生）。"""

    code: str

class FundFlowKwargs(TypedDict, total=False):
    """``fund_flow`` 的 kwargs 契约（由实现签名派生）。"""

    symbols: tuple[Any, ...]

class FundFlowHistoryKwargs(TypedDict, total=False):
    """``fund_flow_history`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    period: str
    count: int

class FundHoldingsKwargs(TypedDict, total=False):
    """``fund_holdings`` 的 kwargs 契约（由实现签名派生）。"""

    code: str
    dates: tuple[Any, ...]

class FundIndustryDistributionKwargs(TypedDict, total=False):
    """``fund_industry_distribution`` 的 kwargs 契约（由实现签名派生）。"""

    code: str
    dates: tuple[Any, ...]

class FundManagerKwargs(TypedDict, total=False):
    """``fund_manager`` 的 kwargs 契约（由实现签名派生）。"""

    code: str

class FundManagerEvalKwargs(TypedDict, total=False):
    """``fund_manager_eval`` 的 kwargs 契约（由实现签名派生）。"""

    mgrid: str

class FundManagerListKwargs(TypedDict, total=False):
    """``fund_manager_list`` 的 kwargs 契约（由实现签名派生）。"""

    code: str

class FundManagerProfileKwargs(TypedDict, total=False):
    """``fund_manager_profile`` 的 kwargs 契约（由实现签名派生）。"""

    mgrid: str

class FundManagerStyleKwargs(TypedDict, total=False):
    """``fund_manager_style`` 的 kwargs 契约（由实现签名派生）。"""

    mgrid: str

class FundManagerYieldKwargs(TypedDict, total=False):
    """``fund_manager_yield`` 的 kwargs 契约（由实现签名派生）。"""

    mgrid: str
    range_: str

class FundNavHistoryKwargs(TypedDict, total=False):
    """``fund_nav_history`` 的 kwargs 契约（由实现签名派生）。"""

    code: str
    page_size: int
    page_index: int

class FundNavHistoryMobKwargs(TypedDict, total=False):
    """``fund_nav_history_mob`` 的 kwargs 契约（由实现签名派生）。"""

    code: str
    page: int
    size: int

class FundPeriodChangeKwargs(TypedDict, total=False):
    """``fund_period_change`` 的 kwargs 契约（由实现签名派生）。"""

    code: str

class FundPublicDatesKwargs(TypedDict, total=False):
    """``fund_public_dates`` 的 kwargs 契约（由实现签名派生）。"""

    code: str

class FundRankKwargs(TypedDict, total=False):
    """``fund_rank`` 的 kwargs 契约（由实现签名派生）。"""

    fund_type: int
    sort_column: str
    sort: str
    page: int
    size: int
    company_id: str
    topic: str
    risk_level: str

class FundRankTrendKwargs(TypedDict, total=False):
    """``fund_rank_trend`` 的 kwargs 契约（由实现签名派生）。"""

    code: str
    range_: str

class FundRatingKwargs(TypedDict, total=False):
    """``fund_rating`` 的 kwargs 契约（由实现签名派生）。"""

    code: str
    page: int
    size: int

class FundSearchKwargs(TypedDict, total=False):
    """``fund_search`` 的 kwargs 契约（由实现签名派生）。"""

    key: str
    order_type: int
    page: int
    size: int

class FundSnapshotKwargs(TypedDict, total=False):
    """``fund_snapshot`` 的 kwargs 契约（由实现签名派生）。"""

    codes: tuple[Any, ...]

class FundYieldCurveKwargs(TypedDict, total=False):
    """``fund_yield_curve`` 的 kwargs 契约（由实现签名派生）。"""

    code: str
    index_code: str

class FuturesKlineKwargs(TypedDict, total=False):
    """``futures_kline`` 的 kwargs 契约（由实现签名派生）。"""

    quote_id: str
    period: str
    count: int
    adjust: str

class FuturesPositionRankKwargs(TypedDict, total=False):
    """``futures_position_rank`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    date: str
    size: int
    page: int

class FuturesRealtimeKwargs(TypedDict, total=False):
    """``futures_realtime`` 的 kwargs 契约（由实现签名派生）。"""

    quote_id: str

class FuturesTradesKwargs(TypedDict, total=False):
    """``futures_trades`` 的 kwargs 契约（由实现签名派生）。"""

    quote_id: str
    max_count: int

class GlobalQuotesKwargs(TypedDict, total=False):
    """``global_quotes`` 的 kwargs 契约（由实现签名派生）。"""

    symbols: tuple[Any, ...]

class GlobalsKwargs(TypedDict, total=False):
    """``globals`` 的 kwargs 契约（由实现签名派生）。"""

    codes: tuple[Any, ...]

class GoodsBarsKwargs(TypedDict, total=False):
    """``goods_bars`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    period: str
    count: int
    start: int
    as_format: Any

class GoodsQuotesKwargs(TypedDict, total=False):
    """``goods_quotes`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    as_format: Any

class GoodwillKwargs(TypedDict, total=False):
    """``goodwill`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    size: int
    page: int
    all_pages: bool
    max_pages: int

class GoodwillMarketKwargs(TypedDict, total=False):
    """``goodwill_market`` 的 kwargs 契约（由实现签名派生）。"""

    size: int
    page: int
    all_pages: bool
    max_pages: int

class HistoryKwargs(TypedDict, total=False):
    """``history`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    period: str
    count: int
    adjust: str
    source: str

class HkAnnouncementsKwargs(TypedDict, total=False):
    """``hk_announcements`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    limit: int
    start_date: str
    end_date: str

class HkQuotesKwargs(TypedDict, total=False):
    """``hk_quotes`` 的 kwargs 契约（由实现签名派生）。"""

    codes: tuple[Any, ...]

class HolderChangesKwargs(TypedDict, total=False):
    """``holder_changes`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    page: int
    size: int

class HolderNumKwargs(TypedDict, total=False):
    """``holder_num`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    size: int

class HolderNumDetailKwargs(TypedDict, total=False):
    """``holder_num_detail`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    size: int
    page: int
    all_pages: bool
    max_pages: int

class HotBoardsKwargs(TypedDict, total=False):
    """``hot_boards`` 的 kwargs 契约（由实现签名派生）。"""

    limit: int

class HotRankKwargs(TypedDict, total=False):
    """``hot_rank`` 的 kwargs 契约（由实现签名派生）。"""

    page: int
    size: int

class IncomeSheetKwargs(TypedDict, total=False):
    """``income_sheet`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    report_date: str
    size: int
    all_pages: bool
    max_pages: int
    raw: bool

class IndexConstituentsKwargs(TypedDict, total=False):
    """``index_constituents`` 的 kwargs 契约（由实现签名派生）。"""

    index: str

class IndexValuationKwargs(TypedDict, total=False):
    """``index_valuation`` 的 kwargs 契约（由实现签名派生）。"""

    index_code: str
    size: int
    page: int

class IndustryIndexKwargs(TypedDict, total=False):
    """``industry_index`` 的 kwargs 契约（由实现签名派生）。"""

    report_date: str
    board_code: str
    size: int
    page: int
    sort_columns: str

class InteractiveQaKwargs(TypedDict, total=False):
    """``interactive_qa`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    keyword: str
    size: int
    page: int

class IntradayKwargs(TypedDict, total=False):
    """``intraday`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str

class IpoCalendarKwargs(TypedDict, total=False):
    """``ipo_calendar`` 的 kwargs 契约（由实现签名派生）。"""

    apply_date: str
    page: int
    size: int

class IpoReviewKwargs(TypedDict, total=False):
    """``ipo_review`` 的 kwargs 契约（由实现签名派生）。"""

    page: int
    size: int

class KlinesKwargs(TypedDict, total=False):
    """``klines`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    period: str
    count: int
    adjust: str

class LimitPoolKwargs(TypedDict, total=False):
    """``limit_pool`` 的 kwargs 契约（由实现签名派生）。"""

    pool: str
    date: str
    page: int
    limit: int

class LimitUpLadderKwargs(TypedDict, total=False):
    """``limit_up_ladder`` 的 kwargs 契约（由实现签名派生）。"""

    date: str

class LonghuKwargs(TypedDict, total=False):
    """``longhu`` 的 kwargs 契约（由实现签名派生）。"""

    date: str
    symbol: str
    page: int
    size: int

class MacQuotesKwargs(TypedDict, total=False):
    """``mac_quotes`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    as_format: Any

class MacroAssetInvestKwargs(TypedDict, total=False):
    """``macro_asset_invest`` 的 kwargs 契约（由实现签名派生）。"""

    size: int
    page: int
    all_pages: bool
    max_pages: int

class MacroBondYieldKwargs(TypedDict, total=False):
    """``macro_bond_yield`` 的 kwargs 契约（由实现签名派生）。"""

    term: str
    size: int
    page: int

class MacroCpiKwargs(TypedDict, total=False):
    """``macro_cpi`` 的 kwargs 契约（由实现签名派生）。"""

    size: int
    page: int

class MacroForexReserveKwargs(TypedDict, total=False):
    """``macro_forex_reserve`` 的 kwargs 契约（由实现签名派生）。"""

    size: int
    page: int
    all_pages: bool
    max_pages: int

class MacroGdpKwargs(TypedDict, total=False):
    """``macro_gdp`` 的 kwargs 契约（由实现签名派生）。"""

    size: int
    page: int

class MacroIndustrialKwargs(TypedDict, total=False):
    """``macro_industrial`` 的 kwargs 契约（由实现签名派生）。"""

    size: int
    page: int
    all_pages: bool
    max_pages: int

class MacroLoanKwargs(TypedDict, total=False):
    """``macro_loan`` 的 kwargs 契约（由实现签名派生）。"""

    size: int
    page: int
    all_pages: bool
    max_pages: int

class MacroLprKwargs(TypedDict, total=False):
    """``macro_lpr`` 的 kwargs 契约（由实现签名派生）。"""

    size: int
    page: int

class MacroMoneySupplyKwargs(TypedDict, total=False):
    """``macro_money_supply`` 的 kwargs 契约（由实现签名派生）。"""

    size: int
    page: int
    all_pages: bool
    max_pages: int

class MacroPmiKwargs(TypedDict, total=False):
    """``macro_pmi`` 的 kwargs 契约（由实现签名派生）。"""

    size: int
    page: int

class MacroPpiKwargs(TypedDict, total=False):
    """``macro_ppi`` 的 kwargs 契约（由实现签名派生）。"""

    size: int
    page: int

class MacroRepoRateKwargs(TypedDict, total=False):
    """``macro_repo_rate`` 的 kwargs 契约（由实现签名派生）。"""

    kind: str
    size: int
    page: int

class MacroReserveRatioKwargs(TypedDict, total=False):
    """``macro_reserve_ratio`` 的 kwargs 契约（由实现签名派生）。"""

    size: int
    page: int
    all_pages: bool
    max_pages: int

class MacroRetailKwargs(TypedDict, total=False):
    """``macro_retail`` 的 kwargs 契约（由实现签名派生）。"""

    size: int
    page: int
    all_pages: bool
    max_pages: int

class MacroSocialFinancingKwargs(TypedDict, total=False):
    """``macro_social_financing`` 的 kwargs 契约（由实现签名派生）。"""

    size: int
    page: int

class MarginKwargs(TypedDict, total=False):
    """``margin`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    days: int
    page: int
    size: int

class MarginDailyKwargs(TypedDict, total=False):
    """``margin_daily`` 的 kwargs 契约（由实现签名派生）。"""

    size: int
    page: int
    all_pages: bool
    max_pages: int

class MarketBreadthKwargs(TypedDict, total=False):
    """``market_breadth`` 的 kwargs 契约（由实现签名派生）。"""

    market: str
    limit: int

class MarketStatKwargs(TypedDict, total=False):
    """``market_stat`` 的 kwargs 契约（由实现签名派生）。"""

    codes: tuple[Any, ...]

class MinuteKwargs(TypedDict, total=False):
    """``minute`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    currentness: str

class MinuteHistoryKwargs(TypedDict, total=False):
    """``minute_history`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    date: int

class MinuteKlinesKwargs(TypedDict, total=False):
    """``minute_klines`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    period: str
    count: int

class MinuteWebKwargs(TypedDict, total=False):
    """``minute_web`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str

class NewsKwargs(TypedDict, total=False):
    """``news`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    page: int
    num: int
    tag: str
    pages: int

class NewsBroadcastKwargs(TypedDict, total=False):
    """``news_broadcast`` 的 kwargs 契约（由实现签名派生）。"""

    date: str
    size: int
    page: int

class NewsFinancialKwargs(TypedDict, total=False):
    """``news_financial`` 的 kwargs 契约（由实现签名派生）。"""

    page: int
    size: int

class NorthboundHoldKwargs(TypedDict, total=False):
    """``northbound_hold`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    hold_date: str
    mutual_type: str
    size: int
    page: int
    sort_columns: str

class NoticesKwargs(TypedDict, total=False):
    """``notices`` 的 kwargs 契约（由实现签名派生）。"""

    symbols: tuple[Any, ...]
    page: int
    size: int

class OptionsListKwargs(TypedDict, total=False):
    """``options_list`` 的 kwargs 契约（由实现签名派生）。"""

    market: str
    size: int
    page: int

class OptionsPositionRankKwargs(TypedDict, total=False):
    """``options_position_rank`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    date: str
    size: int
    page: int

class OptionsSnapshotKwargs(TypedDict, total=False):
    """``options_snapshot`` 的 kwargs 契约（由实现签名派生）。"""

    quote_id: str

class OptionsTrendsKwargs(TypedDict, total=False):
    """``options_trends`` 的 kwargs 契约（由实现签名派生）。"""

    quote_id: str
    ndays: int

class OrgProfileKwargs(TypedDict, total=False):
    """``org_profile`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str

class OrgProfilesKwargs(TypedDict, total=False):
    """``org_profiles`` 的 kwargs 契约（由实现签名派生）。"""

    symbols: tuple[Any, ...]
    size: int

class OrgSeatTradesKwargs(TypedDict, total=False):
    """``org_seat_trades`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    size: int
    page: int
    all_pages: bool
    max_pages: int

class PerformanceKwargs(TypedDict, total=False):
    """``performance`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    report_date: str
    size: int

class ProfileKwargs(TypedDict, total=False):
    """``profile`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str

class QuotesKwargs(TypedDict, total=False):
    """``quotes`` 的 kwargs 契约（由实现签名派生）。"""

    symbols: Any
    policy: Any
    currentness: str
    strict: bool

class QuotesConcurrentKwargs(TypedDict, total=False):
    """``quotes_concurrent`` 的 kwargs 契约（由实现签名派生）。"""

    symbols: tuple[Any, ...]
    workers: int
    as_format: Any

class RankKwargs(TypedDict, total=False):
    """``rank`` 的 kwargs 契约（由实现签名派生）。"""

    market: str
    sort: str
    limit: int
    page: int
    extra_fields: tuple[Any, ...]

class RatingConsensusKwargs(TypedDict, total=False):
    """``rating_consensus`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    page: int
    size: int

class RatingForecastKwargs(TypedDict, total=False):
    """``rating_forecast`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    page: int
    size: int
    sort_columns: str

class ReportsKwargs(TypedDict, total=False):
    """``reports`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    page: int
    size: int

class ResearchReportsKwargs(TypedDict, total=False):
    """``research_reports`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    page: int
    size: int
    begin: str
    end: str

class ResearchVisitsKwargs(TypedDict, total=False):
    """``research_visits`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    page: int
    size: int

class RightsIssueKwargs(TypedDict, total=False):
    """``rights_issue`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    page: int
    size: int

class RiskScanKwargs(TypedDict, total=False):
    """``risk_scan`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    size: int
    page: int

class ScreeningKwargs(TypedDict, total=False):
    """``screening`` 的 kwargs 契约（由实现签名派生）。"""

    query: str
    page: int
    limit: int

class SearchSymbolsKwargs(TypedDict, total=False):
    """``search_symbols`` 的 kwargs 契约（由实现签名派生）。"""

    pattern: str
    limit: int
    market: str

class SectorFlowKwargs(TypedDict, total=False):
    """``sector_flow`` 的 kwargs 契约（由实现签名派生）。"""

    board: str
    sort: str
    limit: int
    page: int

class SecurityCountKwargs(TypedDict, total=False):
    """``security_count`` 的 kwargs 契约（由实现签名派生）。"""

    market: Any
    currentness: str

class SecurityListKwargs(TypedDict, total=False):
    """``security_list`` 的 kwargs 契约（由实现签名派生）。"""

    market: Any
    start: int
    currentness: str

class SecurityListAllKwargs(TypedDict, total=False):
    """``security_list_all`` 的 kwargs 契约（由实现签名派生）。"""

    market: Any
    max_pages: int

class SeoKwargs(TypedDict, total=False):
    """``seo`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    size: int
    page: int
    all_pages: bool
    max_pages: int

class ShareholderChangesKwargs(TypedDict, total=False):
    """``shareholder_changes`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    page: int
    size: int

class ShareholdersKwargs(TypedDict, total=False):
    """``shareholders`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    size: int

class SinaBoardFundFlowKwargs(TypedDict, total=False):
    """``sina_board_fund_flow`` 的 kwargs 契约（由实现签名派生）。"""

    board_code: str
    page: int
    size: int

class SinaFundFlowKwargs(TypedDict, total=False):
    """``sina_fund_flow`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    page: int
    size: int

class SnapshotKwargs(TypedDict, total=False):
    """``snapshot`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    currentness: str

class SouthboundRanksKwargs(TypedDict, total=False):
    """``southbound_ranks`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    size: int
    page: int
    all_pages: bool
    max_pages: int

class StListKwargs(TypedDict, total=False):
    """``st_list`` 的 kwargs 契约（由实现签名派生）。"""

    limit: int
    page: int

class StockAllPerformanceKwargs(TypedDict, total=False):
    """``stock_all_performance`` 的 kwargs 契约（由实现签名派生）。"""

    report_date: str

class StockBaseInfoKwargs(TypedDict, total=False):
    """``stock_base_info`` 的 kwargs 契约（由实现签名派生）。"""

    codes: tuple[Any, ...]

class StockBoardsKwargs(TypedDict, total=False):
    """``stock_boards`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str

class StockChangesKwargs(TypedDict, total=False):
    """``stock_changes`` 的 kwargs 契约（由实现签名派生）。"""

    types: tuple[Any, ...]
    page: int
    size: int

class StockReportDatesKwargs(TypedDict, total=False):
    """``stock_report_dates`` 的 kwargs 契约（由实现签名派生）。"""

    limit: int

class StockValuationKwargs(TypedDict, total=False):
    """``stock_valuation`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str

class SuggestKwargs(TypedDict, total=False):
    """``suggest`` 的 kwargs 契约（由实现签名派生）。"""

    key: str
    limit: int

class SuspensionKwargs(TypedDict, total=False):
    """``suspension`` 的 kwargs 契约（由实现签名派生）。"""

    date: str
    market: str
    size: int
    page: int
    all_pages: bool
    max_pages: int

class SwIndustryKwargs(TypedDict, total=False):
    """``sw_industry`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    size: int
    page: int

class SwIndustryHistoryKwargs(TypedDict, total=False):
    """``sw_industry_history`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    size: int
    page: int

class ThemeAttributionKwargs(TypedDict, total=False):
    """``theme_attribution`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    date: str
    limit: int

class TicksKwargs(TypedDict, total=False):
    """``ticks`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    max_pages: int

class TopHoldersKwargs(TypedDict, total=False):
    """``top_holders`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    end_date: str
    size: int
    page: int
    sort_columns: str
    sort_types: str

class TradeCalendarKwargs(TypedDict, total=False):
    """``trade_calendar`` 的 kwargs 契约（由实现签名派生）。"""

    start: str
    end: str
    market: str

class TradesKwargs(TypedDict, total=False):
    """``trades`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    start: int
    count: int
    currentness: str

class TradingCalendarKwargs(TypedDict, total=False):
    """``trading_calendar`` 的 kwargs 契约（由实现签名派生）。"""

    year: int
    refresh: bool

class UnlockStocksKwargs(TypedDict, total=False):
    """``unlock_stocks`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    begin: str
    end: str
    size: int
    page: int
    sort_columns: str

class UnlocksKwargs(TypedDict, total=False):
    """``unlocks`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    begin: str
    end: str
    size: int

class UsQuotesKwargs(TypedDict, total=False):
    """``us_quotes`` 的 kwargs 契约（由实现签名派生）。"""

    codes: tuple[Any, ...]

class ValuationHistoryKwargs(TypedDict, total=False):
    """``valuation_history`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str
    count: int

class VolumePriceKwargs(TypedDict, total=False):
    """``volume_price`` 的 kwargs 契约（由实现签名派生）。"""

    symbol: str

class WencaiKwargs(TypedDict, total=False):
    """``wencai`` 的 kwargs 契约（由实现签名派生）。"""

    query: str
    page: int
    limit: int
    cookie: str

#: 能力名 → kwargs TypedDict 的映射（供 stub 消费者反查）。
#: 值统一标 Any：TypedDict subclasses 不是 type[TypedDict] 的合法实例。
CAPABILITY_KWARGS: dict[str, Any] = {
    "all_market": AllMarketKwargs,
    "announcements": AnnouncementsKwargs,
    "auction": AuctionKwargs,
    "baidu_kline": BaiduKlineKwargs,
    "baidu_minute": BaiduMinuteKwargs,
    "baidu_quote": BaiduQuoteKwargs,
    "baidu_ticks": BaiduTicksKwargs,
    "baidu_valuation_history": BaiduValuationHistoryKwargs,
    "balance_sheet": BalanceSheetKwargs,
    "bars": BarsKwargs,
    "big_order_flow": BigOrderFlowKwargs,
    "block_quotes": BlockQuotesKwargs,
    "block_trade_stats": BlockTradeStatsKwargs,
    "block_trades": BlockTradesKwargs,
    "board_attribution": BoardAttributionKwargs,
    "board_list": BoardListKwargs,
    "board_member": BoardMemberKwargs,
    "board_members": BoardMembersKwargs,
    "board_rank": BoardRankKwargs,
    "bond_base_info": BondBaseInfoKwargs,
    "bond_history_bill": BondHistoryBillKwargs,
    "bond_kline": BondKlineKwargs,
    "bond_realtime": BondRealtimeKwargs,
    "bond_today_bill": BondTodayBillKwargs,
    "bond_trades": BondTradesKwargs,
    "breaking_news": BreakingNewsKwargs,
    "capital_changes": CapitalChangesKwargs,
    "cash_flow": CashFlowKwargs,
    "chip_distribution": ChipDistributionKwargs,
    "chip_distributions": ChipDistributionsKwargs,
    "concept_index": ConceptIndexKwargs,
    "concept_members": ConceptMembersKwargs,
    "connect_deals": ConnectDealsKwargs,
    "convertible_bond": ConvertibleBondKwargs,
    "convertible_bonds": ConvertibleBondsKwargs,
    "corporate_action": CorporateActionKwargs,
    "dc_query": DcQueryKwargs,
    "dividend_history": DividendHistoryKwargs,
    "earnings_preview": EarningsPreviewKwargs,
    "em_board_members": EmBoardMembersKwargs,
    "em_boards": EmBoardsKwargs,
    "equity_pledge": EquityPledgeKwargs,
    "equity_structure": EquityStructureKwargs,
    "esg_history": EsgHistoryKwargs,
    "esg_rating": EsgRatingKwargs,
    "esg_ratings_all": EsgRatingsAllKwargs,
    "etf_shares": EtfSharesKwargs,
    "ex_bars": ExBarsKwargs,
    "ex_instruments": ExInstrumentsKwargs,
    "ex_quotes": ExQuotesKwargs,
    "executive_holds": ExecutiveHoldsKwargs,
    "f10": F10Kwargs,
    "f10_catalog": F10CatalogKwargs,
    "fin_report": FinReportKwargs,
    "finance": FinanceKwargs,
    "financial_abstract": FinancialAbstractKwargs,
    "forecast": ForecastKwargs,
    "free_holders": FreeHoldersKwargs,
    "fund_asset_allocation": FundAssetAllocationKwargs,
    "fund_base_info": FundBaseInfoKwargs,
    "fund_base_info_multi": FundBaseInfoMultiKwargs,
    "fund_company_archives": FundCompanyArchivesKwargs,
    "fund_company_base_info": FundCompanyBaseInfoKwargs,
    "fund_company_funds": FundCompanyFundsKwargs,
    "fund_company_scale": FundCompanyScaleKwargs,
    "fund_detail": FundDetailKwargs,
    "fund_estimate": FundEstimateKwargs,
    "fund_flow": FundFlowKwargs,
    "fund_flow_history": FundFlowHistoryKwargs,
    "fund_holdings": FundHoldingsKwargs,
    "fund_industry_distribution": FundIndustryDistributionKwargs,
    "fund_manager": FundManagerKwargs,
    "fund_manager_eval": FundManagerEvalKwargs,
    "fund_manager_list": FundManagerListKwargs,
    "fund_manager_profile": FundManagerProfileKwargs,
    "fund_manager_style": FundManagerStyleKwargs,
    "fund_manager_yield": FundManagerYieldKwargs,
    "fund_nav_history": FundNavHistoryKwargs,
    "fund_nav_history_mob": FundNavHistoryMobKwargs,
    "fund_period_change": FundPeriodChangeKwargs,
    "fund_public_dates": FundPublicDatesKwargs,
    "fund_rank": FundRankKwargs,
    "fund_rank_trend": FundRankTrendKwargs,
    "fund_rating": FundRatingKwargs,
    "fund_search": FundSearchKwargs,
    "fund_snapshot": FundSnapshotKwargs,
    "fund_yield_curve": FundYieldCurveKwargs,
    "futures_kline": FuturesKlineKwargs,
    "futures_position_rank": FuturesPositionRankKwargs,
    "futures_realtime": FuturesRealtimeKwargs,
    "futures_trades": FuturesTradesKwargs,
    "global_quotes": GlobalQuotesKwargs,
    "globals": GlobalsKwargs,
    "goods_bars": GoodsBarsKwargs,
    "goods_quotes": GoodsQuotesKwargs,
    "goodwill": GoodwillKwargs,
    "goodwill_market": GoodwillMarketKwargs,
    "history": HistoryKwargs,
    "hk_announcements": HkAnnouncementsKwargs,
    "hk_quotes": HkQuotesKwargs,
    "holder_changes": HolderChangesKwargs,
    "holder_num": HolderNumKwargs,
    "holder_num_detail": HolderNumDetailKwargs,
    "hot_boards": HotBoardsKwargs,
    "hot_rank": HotRankKwargs,
    "income_sheet": IncomeSheetKwargs,
    "index_constituents": IndexConstituentsKwargs,
    "index_valuation": IndexValuationKwargs,
    "industry_index": IndustryIndexKwargs,
    "interactive_qa": InteractiveQaKwargs,
    "intraday": IntradayKwargs,
    "ipo_calendar": IpoCalendarKwargs,
    "ipo_review": IpoReviewKwargs,
    "klines": KlinesKwargs,
    "limit_pool": LimitPoolKwargs,
    "limit_up_ladder": LimitUpLadderKwargs,
    "longhu": LonghuKwargs,
    "mac_quotes": MacQuotesKwargs,
    "macro_asset_invest": MacroAssetInvestKwargs,
    "macro_bond_yield": MacroBondYieldKwargs,
    "macro_cpi": MacroCpiKwargs,
    "macro_forex_reserve": MacroForexReserveKwargs,
    "macro_gdp": MacroGdpKwargs,
    "macro_industrial": MacroIndustrialKwargs,
    "macro_loan": MacroLoanKwargs,
    "macro_lpr": MacroLprKwargs,
    "macro_money_supply": MacroMoneySupplyKwargs,
    "macro_pmi": MacroPmiKwargs,
    "macro_ppi": MacroPpiKwargs,
    "macro_repo_rate": MacroRepoRateKwargs,
    "macro_reserve_ratio": MacroReserveRatioKwargs,
    "macro_retail": MacroRetailKwargs,
    "macro_social_financing": MacroSocialFinancingKwargs,
    "margin": MarginKwargs,
    "margin_daily": MarginDailyKwargs,
    "market_breadth": MarketBreadthKwargs,
    "market_stat": MarketStatKwargs,
    "minute": MinuteKwargs,
    "minute_history": MinuteHistoryKwargs,
    "minute_klines": MinuteKlinesKwargs,
    "minute_web": MinuteWebKwargs,
    "news": NewsKwargs,
    "news_broadcast": NewsBroadcastKwargs,
    "news_financial": NewsFinancialKwargs,
    "northbound_hold": NorthboundHoldKwargs,
    "notices": NoticesKwargs,
    "options_list": OptionsListKwargs,
    "options_position_rank": OptionsPositionRankKwargs,
    "options_snapshot": OptionsSnapshotKwargs,
    "options_trends": OptionsTrendsKwargs,
    "org_profile": OrgProfileKwargs,
    "org_profiles": OrgProfilesKwargs,
    "org_seat_trades": OrgSeatTradesKwargs,
    "performance": PerformanceKwargs,
    "profile": ProfileKwargs,
    "quotes": QuotesKwargs,
    "quotes_concurrent": QuotesConcurrentKwargs,
    "rank": RankKwargs,
    "rating_consensus": RatingConsensusKwargs,
    "rating_forecast": RatingForecastKwargs,
    "reports": ReportsKwargs,
    "research_reports": ResearchReportsKwargs,
    "research_visits": ResearchVisitsKwargs,
    "rights_issue": RightsIssueKwargs,
    "risk_scan": RiskScanKwargs,
    "screening": ScreeningKwargs,
    "search_symbols": SearchSymbolsKwargs,
    "sector_flow": SectorFlowKwargs,
    "security_count": SecurityCountKwargs,
    "security_list": SecurityListKwargs,
    "security_list_all": SecurityListAllKwargs,
    "seo": SeoKwargs,
    "shareholder_changes": ShareholderChangesKwargs,
    "shareholders": ShareholdersKwargs,
    "sina_board_fund_flow": SinaBoardFundFlowKwargs,
    "sina_fund_flow": SinaFundFlowKwargs,
    "snapshot": SnapshotKwargs,
    "southbound_ranks": SouthboundRanksKwargs,
    "st_list": StListKwargs,
    "stock_all_performance": StockAllPerformanceKwargs,
    "stock_base_info": StockBaseInfoKwargs,
    "stock_boards": StockBoardsKwargs,
    "stock_changes": StockChangesKwargs,
    "stock_report_dates": StockReportDatesKwargs,
    "stock_valuation": StockValuationKwargs,
    "suggest": SuggestKwargs,
    "suspension": SuspensionKwargs,
    "sw_industry": SwIndustryKwargs,
    "sw_industry_history": SwIndustryHistoryKwargs,
    "theme_attribution": ThemeAttributionKwargs,
    "ticks": TicksKwargs,
    "top_holders": TopHoldersKwargs,
    "trade_calendar": TradeCalendarKwargs,
    "trades": TradesKwargs,
    "trading_calendar": TradingCalendarKwargs,
    "unlock_stocks": UnlockStocksKwargs,
    "unlocks": UnlocksKwargs,
    "us_quotes": UsQuotesKwargs,
    "valuation_history": ValuationHistoryKwargs,
    "volume_price": VolumePriceKwargs,
    "wencai": WencaiKwargs,
}
