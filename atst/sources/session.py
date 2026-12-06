# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""Web Provider 会话组合层（§33）。

在 :mod:`atst.sources` 注册表（``_ADAPTER_SPECS``，惰性 import 的零依赖适配器）之上
提供一套**原生命名**的便捷会话，
使「取实时行情 / 全市场快照 / K 线 / 指数 / 汇率」等操作统一收口，返回 atst
自有 :class:`~atst.domain.models.Quote` / :class:`~atst.domain.models.Bar`
模型（已归一化到「股 / 元」全局契约——外盘行情例外，其 ``volume`` 是合约手数，
单位由 ``extra["volume_unit"]`` 明示，见 :meth:`~atst.sources._session_market.QuoteSessionMixin.globals`）。

本模块不是路由层：它按精确 Provider 取数，**不会**在源不可用时自动换到别的源，
也不构成 v16 已删除的 ``UnifiedQuoteAPI`` 那类跨源聚合门面。

设计原则
--------
* **原生命名**：不沿用任何第三方库的字段或方法命名，所有输出走 atst 数据模型。
* **零反向语义**：A 股 / 港美股口径下 ``volume`` 恒为成交量（股）、``amount`` 恒为
  成交额（元），不再出现「turnover/volume 互换」这类反直觉约定。外盘行情是**明示的
  例外**：``volume`` 为合约手数并带 ``extra["volume_unit"] == "lot"``（见
  :mod:`atst.sources.global_market` 的"单位归一化"节），按股票股数用会差 100 倍。
* **懒加载**：底层源客户端按需创建，``close()`` 释放。

Quick start::

    from atst.sources.session import web_session
    sess = web_session("sina")
    quotes = sess.quotes(["600519", "000001"])   # -> list[Quote]
    market = sess.all_market(node="hs_a")          # -> list[Quote]
    bars   = sess.klines("sh600519", period="day") # -> list[Bar]
    sess.close()

P4 拆分说明：本模块只保留组合类 ``WebQuoteSession``、生命周期（``__init__`` /
``close`` / 懒加载 ``_c``）与工厂函数；方法体按域纯搬移到 ``atst/sources/_session_*.py``
的域 Mixin（行情/K 线/板块在 :mod:`atst.sources._session_market`，
资金流与基本面在 :mod:`atst.sources._session_info`，百度与扩展源在
:mod:`atst.sources._session_baidu`，其余按域名）。公开 API 不变。

P2-4 域聚合（F4）：全部能力 Mixin 再按 Provider 域聚为 4 个域 Mixin——
``_MarketDataMixin``（行情 / K 线 / 板块 / 资金流 / 行业宏观 / 东财 datacenter
报表 / 东财 EFinance 股票与衍生品 / 百度扩展行情）、``_CorporateMixin``
（公司资料 / 财报 / 股东治理 / 公司事件工具）、``_ResearchMixin``（ESG /
筹码 / 资讯 / 研报与宏观缺口补全）与 ``_FundMixin``（基金排行 / 经理 / 公司 /
移动端扩展）；``WebQuoteSession`` 只继承 ``_SessionBase`` 与这 4 个域类。
公开方法面（``dir()``，184 项）由 ``tests/sources/test_p2_4_session_domains.py``
钉住，不随组合层调整漂移。
"""

from __future__ import annotations

import contextlib
import inspect
from typing import Any

from ..errors import CompatibilityError
from . import _session_market
from ._session_astock import AstockToolkitMixin
from ._session_baidu import BaiduSessionMixin
from ._session_boards import BoardSessionMixin
from ._session_datacenter import DatacenterSessionMixin
from ._session_efinance import (
    DerivativeSessionMixin,
    FundMobSessionMixin,
    StockEfinanceMixin,
)
from ._session_esg_chip import EsgChipSessionMixin
from ._session_fund_v2 import (
    FundCompanySessionMixin,
    FundManagerSessionMixin,
    FundRankSessionMixin,
)
from ._session_fundamental import FundamentalSessionMixin
from ._session_holders import HoldersSessionMixin
from ._session_info import CorporateSessionMixin, FundFlowSessionMixin
from ._session_market import (
    INDEX_SYMBOLS,
    KLINES_PERIOD_ALIASES,
    KlineSessionMixin,
    QuoteSessionMixin,
)
from ._session_news import NewsSessionMixin
from ._session_research import ResearchSessionMixin
from ._session_sector_macro import SectorMacroSessionMixin
from .sources import (
    BOC,
    EASTMONEY,
    HK,
    JSL,
    KLINE,
    KNOWN_SOURCES,
    LOCAL_SOURCE,
    SINA,
    TENCENT,
)

__all__ = [
    "web_session",
    "WebQuoteSession",
    "SOURCE_ALIASES",
    "LOCAL_SOURCE",
    "KLINES_PERIOD_ALIASES",
    "INDEX_SYMBOLS",
]

#: 测试注入缝的原始函数对象（必须在任何测试 patch 之前捕获）。
_ORIGINAL_SHARED_HTTP = _session_market._shared_http

#: 用户友好的源别名 → atst 内部源名。
#:
#: ``_CANONICAL`` 一节把 :data:`~atst.sources.sources.KNOWN_SOURCES` 的**规范源名**
#: 原样登记进来：Provider 绑定表的 ``source`` 字段与 ``Provenance.upstream`` 用的
#: 就是这套名字（``eastmoney`` / ``ths`` / ``cninfo`` / ``wallstreet`` …），内核按
#: 绑定声明的源构造会话，会话层必须无条件接受自己的全部合法取值。少了这一节，
#: 一条溯源登记正确（``source="eastmoney"``）的绑定会在建会话时被判成"未知行情源"。
_CANONICAL: dict[str, str] = {name: name for name in KNOWN_SOURCES}

SOURCE_ALIASES: dict[str, str] = {
    "sina": SINA,
    "tencent": TENCENT,
    "qq": TENCENT,
    "jsl": JSL,
    "hkquote": HK,
    "hk": HK,
    "daykline": KLINE,
    "kline": KLINE,
    "boc": BOC,
    "eastmoney": EASTMONEY,
    "em": EASTMONEY,
    **_CANONICAL,
    LOCAL_SOURCE: LOCAL_SOURCE,
}


def web_session(source: str = SINA, **kwargs: Any) -> WebQuoteSession:
    """创建 HTTP Web 行情会话（原生命名工厂）。

    Example
    -------
    >>> from atst.sources.session import web_session
    >>> sess = web_session("sina")
    >>> sess.quotes(["600519"])
    """
    return WebQuoteSession(source, **kwargs)


class _SessionBase:
    """会话生命周期基类：源校验 / 懒加载客户端 / 释放 / 符号归一。

    供 :class:`WebQuoteSession` 的各域 Mixin 共享（多个 Mixin 依赖
    ``self._c`` / ``self.source_name`` / ``self._kwargs`` / ``self._normalize``）。
    """

    def __init__(self, source: str = SINA, **kwargs: Any) -> None:
        name = SOURCE_ALIASES.get(str(source).lower())
        if name is None:
            raise CompatibilityError(
                f"未知行情源: {source!r}；可选: {sorted(SOURCE_ALIASES)}",
                context={"source": source},
            )
        self.source_name = name
        self.alias = source
        self._kwargs = kwargs
        self._client: Any = None
        #: 复审 D1/D2：过去每个能力方法各自 ``_shared_http()`` 造源——进程级
        #: client 关不掉、``timeout`` 也未注入。现在会话自己持有 HTTP client 与
        #: 本会话创建的所有源实例，预算来自 ``timeout=``，``close()`` 一次释放。
        self._owned_http: Any = None
        self._sources: list[Any] = []
        try:
            self._timeout = float(kwargs.get("timeout", 5.0) or 5.0)
        except (TypeError, ValueError):
            self._timeout = 5.0

    # -- 会话级传输与源工厂（D1/D2 的唯一收口）------------------------------ #
    @staticmethod
    def _injected_http() -> Any | None:
        """测试注入缝：某个域 Mixin 的 ``_shared_http`` 被替换过就采用它。

        生产路径上每个 Mixin 的 ``_shared_http`` 都是 :mod:`_session_market`
        里那一个原函数，本方法返回 ``None``，于是会话走**自己私有**的 client。
        保留这个缝是为了不动既有的几十个"罐头响应"测试——它们正是拿这个钩子
        把假 client 塞进取数链的。判据见
        ``tests/architecture/test_session_lifecycle.py``。
        """
        from importlib import import_module

        for cls in WebQuoteSession.__mro__:
            module_name = cls.__module__
            if not module_name.startswith("atst.sources._session"):
                continue
            hook = getattr(import_module(module_name), "_shared_http", None)
            if hook is not None and hook is not _ORIGINAL_SHARED_HTTP:
                value = hook()
                if value is not None:
                    return value
        return None

    def _http(self) -> Any:
        """本会话**私有**的 HTTP client（惰性创建，``close()`` 时释放）。"""
        if self._owned_http is None:
            injected = self._injected_http()
            if injected is not None:
                self._owned_http = injected
            else:
                from ._base_http import build_client

                self._owned_http = build_client()
        return self._owned_http

    def _source(self, factory: Any, **kwargs: Any) -> Any:
        """经会话创建源：注入私有 client 与预算，并登记生命周期。

        ``timeout`` 只在工厂**真的声明了**该形参时注入——绝不靠 ``**kwargs``
        盲塞，免得某个不认 ``timeout`` 的适配器被静默改坏。
        """
        kwargs.setdefault("client", self._http())
        try:
            accepts_timeout = "timeout" in inspect.signature(factory).parameters
        except (TypeError, ValueError):
            accepts_timeout = False
        if accepts_timeout:
            kwargs.setdefault("timeout", self._timeout)
        source = factory(**kwargs)
        self._sources.append(source)
        return source

    # -- 懒加载客户端 ------------------------------------------------------- #
    @property
    def _c(self):
        if self._client is None:
            if self.source_name == LOCAL_SOURCE:
                raise CompatibilityError(
                    f"{LOCAL_SOURCE!r} 是进程内静态表，没有 HTTP 传输层：该会话不提供行情能力",
                    context={"source": self.source_name},
                )
            from . import create_source

            self._client = create_source(self.source_name, **self._kwargs)
        return self._client

    def close(self) -> None:
        #: 会话创建的源先释放（``try/finally`` 里的 ``src.close()`` 幂等），
        #: 再关私有 HTTP client，最后关 ``_c`` 那条历史懒加载通路。
        for source in self._sources:
            with contextlib.suppress(Exception):
                source.close()
        self._sources.clear()
        if self._owned_http is not None:
            with contextlib.suppress(Exception):
                self._owned_http.close()
            self._owned_http = None
        if self._client is not None:
            self._client.close()
            self._client = None

    def __enter__(self) -> _SessionBase:
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


# --------------------------------------------------------------------------- #
# 域 Mixin（P2-4a/F4）：按 Provider 域聚合能力 Mixin，WebQuoteSession 只组合域类。
# 每个域内的成员保持拆分前的相对顺序；各能力 Mixin 之间无公开方法名冲突
# （tests/sources/test_p2_4_session_domains.py 断言），故域聚合不改变属性解析。
# --------------------------------------------------------------------------- #
class _MarketDataMixin(
    QuoteSessionMixin,
    KlineSessionMixin,
    BoardSessionMixin,
    DatacenterSessionMixin,
    FundFlowSessionMixin,
    SectorMacroSessionMixin,
    BaiduSessionMixin,
    StockEfinanceMixin,
    DerivativeSessionMixin,
):
    """行情域：实时行情 / K 线 / 板块排行 / 资金流 / 行业与宏观 / datacenter 报表。

    聚 :mod:`atst.sources._session_market`、:mod:`atst.sources._session_boards`、
    :mod:`atst.sources._session_datacenter`（东财数据中心具名报表：龙虎榜席位 /
    融资融券 / 宏观 / 热点，以行情衍生数据为主）、:mod:`atst.sources._session_info`
    的资金流半边、:mod:`atst.sources._session_sector_macro`、
    :mod:`atst.sources._session_baidu`（百度行情与查询扩展）以及
    :mod:`atst.sources._session_efinance` 的股票 / 衍生品两半。
    """


class _CorporateMixin(
    CorporateSessionMixin,
    FundamentalSessionMixin,
    HoldersSessionMixin,
    AstockToolkitMixin,
):
    """公司域：F10 资料 / 公告 / 三大报表与评级 / 股东治理 / 公司事件工具。

    聚 :mod:`atst.sources._session_info` 的公司半边、
    :mod:`atst.sources._session_fundamental`（三大报表 / 治理 / 评级预测）、
    :mod:`atst.sources._session_holders`（北向持股 / 十大股东 / 解禁 / 业绩预告）
    与 :mod:`atst.sources._session_astock`（公告 / 分红 / 配股 / 财报摘要 /
    股东变动 / 估值等公司事件衍生）。
    """


class _ResearchMixin(EsgChipSessionMixin, NewsSessionMixin, ResearchSessionMixin):
    """研究域：ESG 评级 / 筹码分布 / 资讯 / 研报与宏观缺口补全。

    聚 :mod:`atst.sources._session_esg_chip`、:mod:`atst.sources._session_news`
    与 :mod:`atst.sources._session_research`（交易日历 / 宏量指标 / ST / 质押 /
    互动易 / 估值史等对标缺口）。
    """


class _FundMixin(
    FundMobSessionMixin,
    FundRankSessionMixin,
    FundManagerSessionMixin,
    FundCompanySessionMixin,
):
    """基金域：基金排行 / 快照 / 经理 / 公司 / 移动端扩展。

    聚 :mod:`atst.sources._session_fund_v2` 全部三支与
    :mod:`atst.sources._session_efinance` 的基金半边（天天基金移动端后端）。
    """


class WebQuoteSession(
    _SessionBase,
    _MarketDataMixin,
    _CorporateMixin,
    _ResearchMixin,
    _FundMixin,
):
    """HTTP Web 行情高层会话。

    收口实时行情、全市场快照、K 线、指数与汇率的便捷调用，底层复用
    :mod:`atst.sources` 的零依赖适配器，返回 atst 自有数据模型。

    这里没有"降级逻辑"可复用：本会话按精确 Provider 取数，源不可用即失败
    （见模块头）。多源切换只存在于内核的显式 ``FallbackPolicy``（§33.6），
    不在这一层。

    P4 起方法体按域拆分到各能力 Mixin（纯搬移）；P2-4 起再按 Provider 域
    聚合为 4 个域 Mixin 后组合（见模块头），公开方法面不变。
    """
