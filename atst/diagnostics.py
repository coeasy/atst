# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""Per-result data-completeness caveats: one emit point, two observers.

A provider can hand back a result that is *successfully retrieved but not what
was asked for* — an empty first page read as "history exhausted", a page limit
cut short, a missing dividend field. Before this module such facts only existed
as a :func:`warnings.warn` line in the calling process' stderr, so an HTTP / WS
/ MCP caller looking at the wire could not tell a clean result from a caveat
carrier (F-45).

Every caveat is therefore emitted exactly once through :func:`record_warning`,
which does two things with it:

* appends a :class:`ResultWarning` to the query-local sink installed by
  :func:`warning_sink` (the executor installs one per query, so the fact rides
  inside ``QueryResult.meta.warnings`` and reaches every service face);
* emits the same text as a :class:`UserWarning`, preserving the long-standing
  in-process behaviour.

The sink is a :class:`~contextvars.ContextVar`, not a module global: concurrent
requests in threads and asyncio tasks each collect their own caveats, and a
warning raised outside any query (CLI tooling, import-time audits) simply has no
sink to write to.
"""

from __future__ import annotations

import contextlib
import contextvars
import warnings
from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum
from typing import Any

__all__ = [
    "WarningCode",
    "EMPTY_EXPLAINED_CODES",
    "ResultWarning",
    "current_warnings",
    "record_warning",
    "warning_sink",
]


class WarningCode(str, Enum):
    """The closed set of caveat kinds a result can carry.

    Declared as an Enum rather than a string set so a typo cannot create a
    silent sixth observation: every emission site references a member, and the
    architecture gate fails when a declared member has no emission site.
    """

    #: ``bars`` 分页因盘中锚点漂移提前终止：实取根数 < 请求根数，且不是历史耗尽。
    BARS_ANCHOR_DRIFT = "bars_anchor_drift"
    #: ``bars`` 首页即空响应：判据取服务端当次声明数——0 是该标的无此周期历史，N>0 却回 0
    #: 个记录字节是空桩；两者都不是"更早的历史已取完"（那只会表现为短页）。
    BARS_EMPTY_FIRST_PAGE = "bars_empty_first_page"
    #: ``bars`` 由某个 Provider 返回了 **0 根**，且这个空结果不是"历史耗尽"（耗尽只会
    #: 表现为短页）。``BARS_EMPTY_FIRST_PAGE`` 只覆盖 tdx 的空桩判据（它要读服务端声明
    #: 数），其余后端——尤其 Web 源对不支持的标的/周期直接回空数组——此前一字不说，
    #: 于是"代码不存在""市场不支持""该源覆盖不到"三种完全不同的处境在结果里长得一模一样：
    #: ``ok`` + 0 行 + 零告警。实测 ``bars("bj430047", provider="auto")`` 落到腾讯后正是
    #: 这个形状。这条判据在执行器出口统一发射，与后端无关。
    BARS_EMPTY_RESULT = "bars_empty_result"
    #: ``bars`` 的一页记录里**超过半数**落在值域之外。这不是"有几个字段可疑"，而是这一页
    #: 根本不是该标的的记录：代码不存在时主站回的是缓冲里的别的标的，记录布局错位时日期
    #: 会解成 ``8047-92-78``。门槛取严格多数而非"全部"，是因为真实错位页的头一根常常恰好
    #: 还对得上（实测 ``sh999999`` 是 1 根干净 + 4 根越域）。这些行已从结果里**丢弃**
    #: （返回空 + 本条告警），因为把已知不可用的行交给调用方，比返回空更坏——下游会当真。
    BARS_PAGE_UNUSABLE = "bars_page_unusable"
    #: 批量 ``quotes`` 只取回了部分标的的行情：逐只失败被隔离，结果不完整。
    #: 全部失败不走这条——那是一次 ``AllHostsUnreachable``，不是一袋瑕疵数据。
    QUOTES_PARTIAL_FAILURE = "quotes_partial_failure"
    #: ``quotes`` 由某个 Provider 返回 **0 行**（请求本身非空）。与 ``bars`` 的空结果
    #: 同形：Web 源对不认识的代码 / 不受支持的市场会直接回空数组，此前结果是
    #: ``ok`` + 0 行 + 零告警，调用方无法区分"代码不存在""市场不受支持""该源覆盖不到"。
    #: 这条判据在执行器出口统一发射，与后端无关； ``QUOTES_PARTIAL_FAILURE`` 管的是
    #: "取到一部分"，这条管的是"一行都没取到"。
    QUOTES_EMPTY_RESULT = "quotes_empty_result"
    #: 解码层对某一页的判断：实收记录数少于声明数、字段布局哨兵异常等。
    DECODE_CAVEAT = "decode_caveat"
    #: 解出来的行里，有字段落在库自己声明的取值域之外（市场编号、代码、日期形状）。
    #: 与 ``DECODE_CAVEAT`` 的区别是发射者：那条是解码层自己承认的瑕疵，这条是本模块
    #: 在出口处重新量出来的——布局未经真机 golden 锁定的命令（G3 的 0x000F/0x0010）
    #: 页内字节数对得上，解码层因此一个字都不说，而值已经错位（G7）。
    FIELD_OUT_OF_DOMAIN = "field_out_of_domain"
    #: ``export_security_list`` 首页即空响应：不代表该市场没有证券。
    SECURITY_LIST_EMPTY_FIRST_PAGE = "security_list_empty_first_page"
    #: ``export_security_list`` 在 ``max_pages`` 内未取尽（最后一页仍为满页）。
    SECURITY_LIST_PAGE_LIMIT = "security_list_page_limit"
    #: 分块文件下载累计字节数小于服务端报告的 ``total_len``。
    FILE_DOWNLOAD_SHORT = "file_download_short"
    #: 复权事件缺前收盘价：每股现金红利被忽略，价格因子是近似值。
    ADJUST_PREV_CLOSE_MISSING = "adjust_prev_close_missing"
    #: 复权窗口向后延伸取数失败，退回原窗口：早期事件的前收盘价取不到，后复权因子
    #: 会随请求的 ``count`` 漂移（同一根 bar 短/长窗口两个值）。
    ADJUST_WINDOW_EXTEND_FAILED = "adjust_window_extend_failed"
    #: 交易日历未覆盖该年：节假日按无节假日处理。
    CALENDAR_YEAR_UNCOVERED = "calendar_year_uncovered"
    #: 在线交易日历校准失败（无网 / 上游异常），已回落到手动覆盖或内置表。
    #: 回落本身是明确的降级，不是静默换源：结果行带 ``freshness`` 标记。
    CALENDAR_ONLINE_FALLBACK = "calendar_online_fallback"
    #: 新浪全市场分页重试后仍缺页。
    WEB_SINA_PAGES_MISSING = "web_sina_pages_missing"
    #: 新浪全市场 ``page_size`` 超出单页上限（实测 ``num`` 超 100 只回 100 行）而被钳制。
    WEB_SINA_PAGE_SIZE_CLAMPED = "web_sina_page_size_clamped"
    #: 新浪全市场某页记录缺关键字段：缺 ``symbol`` 的行被丢弃，缺价量字段的行按 0
    #: 返回——结果不完整，调用方必须知道。
    WEB_SINA_MARKET_FIELD_MISSING = "web_sina_market_field_missing"
    #: 新浪全市场在 ``max_pages`` 内未取尽（最后一页仍为满页）。
    WEB_SINA_PAGE_LIMIT = "web_sina_page_limit"
    #: 新浪全市场前置计数接口（``getHQNodeStockCount``）不可用（失败 / 非数字 /
    #: 结构异常），已降级为分页探测：空结果无法区分"节点无标的"与"上游异常"，
    #: 页数也无法由总数推导。
    WEB_SINA_COUNT_UNAVAILABLE = "web_sina_count_unavailable"
    #: 新浪全市场节点确实没有标的（计数返回 0，或计数与首页同时为空数组）。
    #: 与上游异常回空不同形：这是**可解释的空**，不是错误。
    WEB_SINA_NODE_EMPTY = "web_sina_node_empty"
    #: 新浪全市场实际取到的条数与计数接口给出的总数不符（缺条 / 服务端少给）。
    WEB_SINA_MARKET_COUNT_MISMATCH = "web_sina_market_count_mismatch"
    #: 腾讯全市场**代码枚举**阶段某页失败即停：返回的是被截断的代码表，全市场不完整。
    #: 与 ``WEB_TENCENT_BATCH_FAILED`` 的分工是阶段不同——这条管"枚举出了多少只"，
    #: 那条管"枚举到的这批行情取回来没有"。
    WEB_TENCENT_PAGES_MISSING = "web_tencent_pages_missing"
    #: 腾讯全市场单批重试后仍失败，结果不完整。
    WEB_TENCENT_BATCH_FAILED = "web_tencent_batch_failed"
    #: 腾讯 K 线整批 ``amount`` 恒为 0：该字段不可用于计算。
    WEB_TENCENT_AMOUNT_ALL_ZERO = "web_tencent_amount_all_zero"
    #: 任一 Web 源的 K 线整批 ``amount`` 恒为 0：该源本周期不返回成交额字段。
    #: 与 ``WEB_TENCENT_AMOUNT_ALL_ZERO`` 同义，只是不绑定具体源——新浪日线、
    #: 腾讯 mkline 之外的周期都会走到这一条。之所以不干脆复用腾讯那条：
    #: 告警码是调用方用来分流处置的标识，把"新浪也这样"写成"腾讯"是让读的人找错源。
    WEB_AMOUNT_ALL_ZERO = "web_amount_all_zero"
    #: Web 源的 K 线**部分**行 ``amount`` 为 0（其余行有值）：这些行的成交额是
    #: **缺失**，不是真的零成交。整批全 0 有 ``WEB_AMOUNT_ALL_ZERO`` 管，个别行
    #: 缺失此前一个字都不说——调用方拿 ``amount == 0`` 去算均价会得到 inf。
    WEB_AMOUNT_PARTIALLY_MISSING = "web_amount_partially_missing"
    #: 东财报表在 ``max_pages`` 内未取尽。
    WEB_EASTMONEY_PAGE_LIMIT = "web_eastmoney_page_limit"
    #: 基金排行请求的 ``sort_column`` 不在本包声明的常用列词表里：请求原样发出，
    #: 但调用方应当知道自己要的那一列没被声明过（第 26 轮 F-80）。
    WEB_FUND_SORT_COLUMN_UNDECLARED = "web_fund_sort_column_undeclared"
    #: 声明的 ``currentness`` 要求当期数据，而执行 channel 给不出可判据的证据（本地文件）。
    #: 见 :mod:`atst.runtime.freshness`；``strict=True`` 时它不是告警而是失败。
    CURRENTNESS_UNPROVEN = "currentness_unproven"
    #: ``bars`` 请求了日期区间，但取回的那一页并没有盖住区间起点——协议是"从最新往回
    #: 数 ``count`` 根"，区间起点比这更早时只能拿到区间的一段。这不静默：它记进
    #: ``warnings``，``strict=True`` 时直接失败。
    BARS_RANGE_UNCOVERED = "bars_range_uncovered"
    #: ``bars`` 的日期区间落在取回 K 线**跨度的内部**（区间两侧都有 bar）却一根都没命中，
    #: 且周期是**粗周期**（``week``/``month``/``season``/``year``）。这些周期的 bar 以
    #: 「周期末的那个交易日」为 ``datetime``（未走完的周期取最新交易日），窗口落在周期内部
    #: 时按日期裁剪必然为空——结果不是"这些日期没有行情"，而是"这一段被周期本身吃掉了"。
    #: 与 :data:`BARS_RANGE_UNCOVERED` 的分工：那条管"页没取到区间之前"，这条管"取到了、
    #: 区间被夹在两段之间却命中不到"。
    BARS_RANGE_INTERIOR_EMPTY = "bars_range_interior_empty"
    #: 0x052D 指数**分钟线**的成交量是服务端名义值（按名义口径等于成交额/100），不是
    #: 真实成交股数。日线族的指数成交量按「手」下发、已由解析器折算；分钟族这个字段换算
    #: 不出真实股数（乘 100 只会得到成交额本身），所以原样返回并发告警，不伪造数值。
    INDEX_MINUTE_VOLUME_NOMINAL = "index_minute_volume_nominal"
    #: 0x052D 指数**分钟线**的成交量与服务端名义口径（=成交额/100）差了一个数量级以上：
    #: 2026-10 实测唯一偏离的形状是指数 60min 的当日首根（10:30），服务端下发的 volume
    #: 比名义口径低约 97 倍，而同一时段由 15min/30min 聚合出的 amount 完全吻合。原始字节
    #: 手工核对确认记录边界精确耗尽（解析器无错位），即**服务端自己下发的不一致值**。
    #: 命中时与 :data:`INDEX_MINUTE_VOLUME_NOMINAL` 同时出发，提示该字段不可当可信成交量。
    INDEX_MINUTE_VOLUME_INCONSISTENT = "index_minute_volume_inconsistent"
    #: ``provider='auto'`` 跨源出数：首个候选 Provider 失败，实际由后续候选出数。
    #: 自动选源不是静默换源——这条随结果出发，与 Provenance 的
    #: ``requested_provider='auto'`` + ``fallback`` 标记互为印证。
    AUTO_PROVIDER_FALLBACK = "auto_provider_fallback"
    #: 门面 ``WebQuoteClient`` 显式传多源列表才走的有序降级（P1-5）：这是调用侧
    #: 显式 legacy 策略，不是缺省行为——缺省单源 fail-fast。跨源容错的正路是
    #: 内核 ``FallbackPolicy`` → ``ProviderOrchestrator``；这条在显式多源构造时
    #: 出发，提示新代码改走内核通道。
    WEB_FACADE_LEGACY_DEGRADE = "web_facade_legacy_degrade"


#: 已经解释过"为什么一根都没回来"的类别。执行器出口那条泛化的 ``bars_empty_result``
#: 见到其中之一就**不再补一条**：
#:
#: * ``bars_empty_first_page``——tdx 的空桩，信息更具体（带服务端当次声明的记录数）；
#: * ``bars_page_unusable``——回来过一页，但那一页不是该标的的记录，已被丢弃。
#:
#: 三条并排只会让读的人以为出了三个问题，而实际是同一件事的三段解释。
#:
#: 这张关系表放在类别定义旁边而不是写进发射点，是因为"哪些类别已经解释过同一件事"
#: 属于类别之间的语义关系，不属于某一个发射点——发射点若各写一份，下一个新增的空结果
#: 判据就会漏掉它。
EMPTY_EXPLAINED_CODES: frozenset[WarningCode] = frozenset(
    {WarningCode.BARS_EMPTY_FIRST_PAGE, WarningCode.BARS_PAGE_UNUSABLE}
)


@dataclass(frozen=True, slots=True)
class ResultWarning:
    """One caveat attached to the result it describes."""

    code: WarningCode
    message: str

    def __post_init__(self) -> None:
        if not isinstance(self.code, WarningCode):
            raise ValueError(f"warning code must be a WarningCode, got {self.code!r}")
        if not self.message.strip():
            raise ValueError("warning message must not be empty")

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code.value, "message": self.message}


_WARN_SINK: contextvars.ContextVar[list[ResultWarning] | None] = contextvars.ContextVar(
    "atst_warning_sink", default=None
)


def _emit(code: WarningCode, message: str, *, stacklevel: int) -> None:
    warnings.warn(f"[{code.value}] {message}", UserWarning, stacklevel=stacklevel + 2)


def record_warning(
    code: WarningCode,
    message: str,
    *,
    stacklevel: int = 2,
    stderr: bool = True,
) -> None:
    """Emit one caveat: into the active query sink (if any) and as ``UserWarning``.

    ``stacklevel`` keeps the meaning it has for a :func:`warnings.warn` written
    straight at the emit site, so converting a call does not move who the
    warning points at.

    ``stderr=False`` records the caveat on the result without nagging the
    process again. It exists for the emit sites that already deduplicate their
    warning in their own state (an adjustment hint, an uncovered calendar year):
    that dedupe is a courtesy to the terminal, and it must not decide whether a
    *particular* result says "I carry this defect".
    """
    if not isinstance(code, WarningCode):
        raise TypeError(f"unknown warning code {code!r}（新增类别请在 WarningCode 里声明）")
    sink = _WARN_SINK.get()
    if sink is not None:
        sink.append(ResultWarning(code=code, message=message))
    if stderr:
        # +2：跳过 record_warning 与 _emit 这两层转发帧，保持发射点原有的指向。
        _emit(code, message, stacklevel=stacklevel)


def current_warnings() -> tuple[ResultWarning, ...]:
    """当前线程/任务上已收集、但还没随结果出发的瑕疵（只读快照）。

    请求-响应路径不需要它——那里整段包在 :func:`warning_sink` 里，收集器就握在调用方
    手上。需要它的是**推送**路径：流式回调（``on_quote``）拿不到那层上下文管理器，
    但它同样要把"这一帧带瑕疵"说出去，否则流式消费方就成了唯一看不到告警的入口。
    """
    sink = _WARN_SINK.get()
    return tuple(sink) if sink else ()


@contextlib.contextmanager
def warning_sink() -> Iterator[list[ResultWarning]]:
    """Collect caveats raised while the block runs, isolated per thread/task."""
    collected: list[ResultWarning] = []
    token = _WARN_SINK.set(collected)
    try:
        yield collected
    finally:
        _WARN_SINK.reset(token)
