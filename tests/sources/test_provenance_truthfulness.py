"""溯源真实性对拍（复审 A1/D3 的机械判据）。

**旗舰不变量**：``Provenance.upstream`` 说的是"这批数到底是谁给的"。它不是注释、
不是文档、不是 ``source`` 字段的自我声明——必须能被外部事实对拍。这里的外部事实
就是**真正被访问的主机名**：拦截 :class:`~atst.sources.base.HttpClient`，跑一遍
能力，记下 host，再与绑定声明的 ``source`` 对。

为什么必须有这条判据
--------------------
复审 A1/D3 实测：``derived`` 的 117 条 ``web_session`` 绑定**全部**登记
``source="sina"``，而只有 5 条真走新浪，其余 106 条走东财 datacenter / 天天基金、
2 条走腾讯、2 条走同花顺、1 条走华尔街见闻、1 条走巨潮。也就是说
``Provenance.upstream`` 在 112 条能力上一直在说谎，而没有任何测试看得见——
``source`` 字段只是"声明"，声明错了不会红。

本判据的三条不变量
------------------
1. 每条 ``web_session`` 绑定的 ``source`` 必须是会话层认得的源名
   （:data:`~atst.sources.session.SOURCE_ALIASES`）——否则内核按它建会话会当场
   抛"未知行情源"，一个声明期发现不了的运行时炸弹。
2. 能力实际访问的**全部** host 必须同属一个厂商，且该厂商等于声明的 ``source``。
   跨厂商即失败：一条能力偷偷换源（"静默换源"）在这里无处可藏。
3. ``source`` 为 :data:`~atst.sources.sources.LOCAL_SOURCE` 的能力**一个字节都
   不许联网**——它是"进程内静态表"，反过来，"有上游却声称本地"同样是假话。

怎么跑而不上网
--------------
把四个 ``HttpClient`` 实现的 ``get`` / ``post`` 换成"记 host 后抛"的桩，
``time.sleep`` 置空让重试退避不真的睡。样本入参由
:func:`atst.providers.schema.capability_schema` 的 ``required`` 推导——参数契约
只有一份，判据跟着它走，不另抄一张样例表。
"""

from __future__ import annotations

import time
import urllib.parse
import warnings
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest

from atst.client.api import Client
from atst.providers import MIGRATED_BINDINGS
from atst.providers.schema import capability_schema
from atst.sources import _base_http
from atst.sources.session import SOURCE_ALIASES
from atst.sources.sources import LOCAL_SOURCE

pytestmark = pytest.mark.unit

#: 厂商 → 它名下的主机后缀。**新增上游必须先在这里登记**：没登记的主机名会让
#: 判据直接红（"未登记厂商的 host"），而不是被当成"反正不属于别人"放过。
VENDOR_HOSTS: dict[str, tuple[str, ...]] = {
    "sina": ("sina.com.cn", "sinajs.cn", "sina.cn"),
    "tencent": ("gtimg.cn", "qq.com"),
    "eastmoney": ("eastmoney.com", "1234567.com.cn"),
    "ths": ("10jqka.com.cn", "iwencai.com"),
    "wallstreet": ("wallstcn.com",),
    "cninfo": ("cninfo.com.cn",),
    "baidu": ("baidu.com",),
    "boc": ("bankofchina.com",),
    "jsl": ("jisilu.cn",),
}

#: ``source`` 词表之外的第三方出数源（复审 D3 的**已知缺口**，不是豁免）。
#:
#: 这三条能力的适配器挂在 ``atst/sources/eastmoney/`` 下、provider 也登记为
#: eastmoney，但真正出数的是三家没进 ``KNOWN_SOURCES`` 的站点。``upstream`` 只能
#: 写一个会话层认得的源名（内核要按它建客户端），所以声明暂时仍是 ``eastmoney``；
#: 这里把**真实 host** 逐字钉死——站点一变就红，逼着先把源建模进注册表再改。
THIRD_PARTY_ORIGINS: dict[str, str] = {
    "macro_repo_rate": "www.chinamoney.com.cn",
    "macro_social_financing": "data.mofcom.gov.cn",
    "news_broadcast": "content-api.cctv.com",
}

#: 观测不到 host 的能力（建连前就失败），逐条给理由。
#:
#: 这张表只准收"参数契约本身要求外部凭证"这类结构性原因；**不准**用来兜
#: "我懒得查它到底连谁"。
UNOBSERVABLE: dict[str, str] = {
    "wencai": "i问财必须带 cookie（ATST_WENCAI_COOKIE），未配置时在建连前抛 WebSourceError",
}

#: ``required`` 参数按名字取样本值；取不到再按 JSON 类型兜底。
_SAMPLE: dict[str, Any] = {
    "symbol": "600519",
    "code": "600519",
    "symbols": ["600519"],
    "codes": ["600519"],
    "index": "000300",
    "date": "2025-01-02",
    "start_date": "2025-01-01",
    "end_date": "2025-01-31",
    "trade_date": "2025-01-02",
    "report_date": "2024-09-30",
    "keyword": "茅台",
    "query": "茅台",
    "q": "茅台",
    "report": "performance",
}

WEB_SESSION_BINDINGS = tuple(b for b in MIGRATED_BINDINGS if b.backend == "web_session")


def vendor_of(host: str) -> str | None:
    """主机名 → 厂商；未登记返回 ``None``（判据据此报"新上游没登记"）。"""
    for vendor, suffixes in VENDOR_HOSTS.items():
        if any(host == s or host.endswith("." + s) for s in suffixes):
            return vendor
    return None


def _sample_value(name: str, spec: dict[str, Any]) -> Any:
    if name in _SAMPLE:
        return _SAMPLE[name]
    kind = spec.get("type")
    if kind == "integer":
        return 1
    if kind == "array":
        return ["600519"]
    if kind == "boolean":
        return False
    return "600519"


def _sample_call(schema: dict[str, Any]) -> tuple[list[Any], dict[str, Any]]:
    """按能力自己的参数契约造一次合法调用（``required`` 之外的走默认值）。"""
    parameters = schema.get("parameters") or {}
    properties = parameters.get("properties") or {}
    required = parameters.get("required") or []
    positional = parameters.get("positional") or []
    args: list[Any] = []
    kwargs: dict[str, Any] = {}
    for name in required:
        value = _sample_value(name, properties.get(name) or {})
        if name in positional:
            args.append(value)
        else:
            kwargs[name] = value
    return args, kwargs


@contextmanager
def _intercepted(hosts: list[str]) -> Iterator[None]:
    """把四个 ``HttpClient`` 实现的出站请求换成"记 host 后抛"。

    抛而不是返回假响应：假响应会继续走进解析层，可能触发二次请求甚至写盘；
    抛在第一个出站请求上，既拿到"它想连谁"这个唯一事实，又保证一次都不真的出网。
    """

    def _make() -> tuple[Any, Any]:
        def _get(self: Any, url: str, **_kwargs: Any) -> Any:
            hosts.append(urllib.parse.urlsplit(url).hostname or "")
            raise RuntimeError("provenance-probe: 出站请求被拦截")

        def _post(self: Any, url: str, **_kwargs: Any) -> Any:
            hosts.append(urllib.parse.urlsplit(url).hostname or "")
            raise RuntimeError("provenance-probe: 出站请求被拦截")

        return _get, _post

    classes = (
        _base_http.HttpClient,
        _base_http.UrllibClient,
        _base_http.StdlibPooledClient,
        _base_http.HttpxClient,
    )
    saved = [(cls, cls.get, cls.post) for cls in classes]
    try:
        for cls in classes:
            get, post = _make()
            cls.get = get  # type: ignore[method-assign]
            cls.post = post  # type: ignore[method-assign]
        yield
    finally:
        for cls, get, post in saved:
            cls.get = get  # type: ignore[method-assign]
            cls.post = post  # type: ignore[method-assign]


@pytest.fixture(scope="module")
def observed() -> dict[tuple[str, str], tuple[tuple[str, ...], str]]:
    """跑一遍全部 ``web_session`` 绑定，返回 ``(provider, capability) -> (hosts, 错误名)``。

    一次跑完再逐条断言：``Client`` 的构造（注册表 + 规划器）比一次桩调用贵得多，
    237 条绑定各建一次会把一条单元判据拖成集成测试。
    """
    results: dict[tuple[str, str], tuple[tuple[str, ...], str]] = {}
    real_sleep = time.sleep
    client = Client()
    try:
        time.sleep = lambda *_a, **_k: None  # type: ignore[assignment]
        #: 探针只关心"它想连谁"：能力内部按设计发出的瑕疵告警（例如交易日历在线
        #: 校准失败回落内置表）在这里是预期的，不该污染判据输出。
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            for binding in WEB_SESSION_BINDINGS:
                schema = capability_schema(
                    binding.capability, provider=binding.provider, channel=binding.channel
                )
                args, kwargs = _sample_call(schema)
                hosts: list[str] = []
                error = ""
                try:
                    with _intercepted(hosts):
                        client.call(binding.capability, *args, provider=binding.provider, **kwargs)
                except Exception as exc:  # noqa: BLE001 —— 任何异常都不影响"它连了谁"这个事实
                    error = type(exc).__name__
                results[(binding.provider, binding.capability)] = (
                    tuple(sorted({h for h in hosts if h})),
                    error,
                )
    finally:
        time.sleep = real_sleep  # type: ignore[assignment]
        client.close()
    return results


def test_every_declared_source_is_a_known_source_name() -> None:
    """不变量 1：声明期校验不查这一条，建会话时才会炸——这里提前钉住。"""
    unknown = {
        (b.provider, b.capability, b.source)
        for b in WEB_SESSION_BINDINGS
        if b.source not in SOURCE_ALIASES
    }
    assert not unknown, (
        "以下绑定声明的 source 不是会话层认得的源名（内核按它建 WebQuoteSession 会抛"
        f"'未知行情源'）：{sorted(unknown)}"
    )


@pytest.mark.parametrize(
    "binding",
    WEB_SESSION_BINDINGS,
    ids=lambda b: f"{b.provider}:{b.capability}",
)
def test_upstream_matches_the_hosts_actually_contacted(
    binding: Any, observed: dict[tuple[str, str], tuple[tuple[str, ...], str]]
) -> None:
    """不变量 2/3：``source`` 声明的厂商 == 实际连的厂商。"""
    hosts, error = observed[(binding.provider, binding.capability)]
    where = f"{binding.provider}:{binding.capability}（source={binding.source!r}，错误={error or '无'}）"

    if binding.source == LOCAL_SOURCE:
        assert not hosts, f"{where} 声称是进程内静态表，却真的访问了 {list(hosts)}"
        return

    if not hosts:
        reason = UNOBSERVABLE.get(binding.capability)
        assert reason, (
            f"{where} 一次出站请求都没发生，判据看不见它的溯源。"
            "要么把入参补进 _SAMPLE 让它真的走到网络层，要么在 UNOBSERVABLE 里写清结构性原因"
        )
        return

    third_party = THIRD_PARTY_ORIGINS.get(binding.capability)
    if third_party is not None:
        assert list(hosts) == [third_party], (
            f"{where} 的第三方出数源变了：登记的是 {third_party!r}，实际 {list(hosts)}。"
            "站点变更必须先更新 THIRD_PARTY_ORIGINS（并把该源建模进 KNOWN_SOURCES）"
        )
        return

    unclassified = [h for h in hosts if vendor_of(h) is None]
    assert not unclassified, (
        f"{where} 访问了没登记厂商的主机 {unclassified}：先把厂商与主机后缀加进 VENDOR_HOSTS，"
        "再让绑定声明它——不允许用'不认识'换'不检查'"
    )

    vendors = {vendor_of(h) for h in hosts}
    assert vendors == {binding.source}, (
        f"{where} 的溯源声明与实际出数不符：声明的 source 是 {binding.source!r}，"
        f"实际连的是 {sorted(vendors)}（{list(hosts)}）。"
        "``source`` 是 Provenance.upstream 的唯一来源，登记错等于给用户发假通行证，"
        "量纲也会按错的源解释"
    )


def test_the_probe_covers_the_whole_web_session_surface() -> None:
    """判据自己的防空转：绑定集合不能悄悄缩水到几条。"""
    assert len(WEB_SESSION_BINDINGS) >= 200, (
        f"web_session 绑定只剩 {len(WEB_SESSION_BINDINGS)} 条：判据的覆盖面正在失效"
    )
