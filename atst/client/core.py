# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""客户端共享核心：同步 / 异步客户端共用的纯协议构造与校验 SSOT。

入参守卫（``_require_*`` / ``_normalize_symbols`` / ``period_to_category`` 等）一律报
:class:`~atst.errors.ValidationError`（E1010 / HTTP 422 / 不可重试）：把参数写错的是调用方，
不是服务器，也不是协议对端。第 25 轮 G34 之前它们报 :class:`~atst.errors.ParseError`，
对外因此是 502 且 ``RetryAdvice(retryable=True, switch_host=True)``——一个确定会同样失败的
请求被建议换主机重打。协议事实（命令离线、市场未验证、收到的脏字节）仍归各自的 E2xxx/E3xxx。
"""

from __future__ import annotations

import datetime as _dt
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..domain.finance import to_capital_changes
from ..domain.models import Bar, CapitalChange, Quote
from ..domain.period import PERIOD_ALIASES
from ..domain.symbol import to_tdx_market
from ..errors import (
    CommandOffline,
    NotImplementedFeature,
    ValidationError,
)
from ..protocol.commands import CMD, STATUS_OFFLINE, get_command
from ..protocol.parsers.std7709 import KlineCategory
from ..providers import UNVERIFIED_FAMILY_METHODS

__all__ = [
    "OutputFormat",
    "_PREFIX_MARKET",
    "_bars_body",
    "_emit",
    "_encode_gbk_field",
    "_guard_offline",
    "_guard_unverified_family",
    "_normalize_symbols",
    "_quote_body",
    "_require_bool",
    "_require_int",
    "_require_output_format",
    "_require_yyyymmdd",
    "_row_to_bar",
    "_row_to_capital",
    "_row_to_quote",
    "ROW_CONVERTERS",
    "RowConverter",
    "_standard_market_id",
    "period_to_category",
    "split_symbol",
]

OutputFormat = str
_PREFIX_MARKET: dict[str, int] = {"sh": 1, "sz": 0, "bj": 2}
#: 市场的数字写法，从 :data:`_PREFIX_MARKET` 的值派生：CLI、HTTP、MCP 三张面把这个旋钮声明成
#: 字符串（``--market`` 的缺省就是 ``"0"``），所以 ``"0"/"1"/"2"`` 是同一份契约的另一半写法，
#: 不是对脏输入的宽容。只认前缀会让那三张面连自己声明的缺省值都解不开——2026-09-22 盘中实测
#: ``atst security-count`` 与 ``GET /v13/security/count`` 都当场 E3040。
_MARKET_IDS_BY_TEXT: dict[str, int] = {str(value): value for value in _PREFIX_MARKET.values()}
_OUTPUT_FORMATS = frozenset({"dict", "tuple", "dataframe"})


def _require_bool(name: str, value: Any) -> bool:
    if not isinstance(value, bool):
        raise ValidationError(
            f"{name} 必须是 bool，收到 {type(value).__name__}: {value!r}",
            context={"field": name, "value": value},
        )
    return value


def _require_int(
    name: str,
    value: Any,
    *,
    minimum: int | None = None,
    maximum: int | None = None,
) -> int:
    """整数实参的域闸：形状或区间不合就是**调用方的错**（E1010 / 422 / 不可重试）。

    第 25 轮 G34：这里过去抛 :class:`ParseError`，而它是 ``ProtocolError`` 的子类，
    对外带着 ``http_status = 502`` 与 ``RetryAdvice(retryable=True, switch_host=True)``。
    于是 ``Client.bars(..., start=70000)`` 这一格写错的数字，在 HTTP 面上回 502、
    在 WS/MCP 面上回 E3040，并且**建议客户端换主机重试**——一个确定会再次失败的请求
    被登记成服务器/上游故障。域闸本身（``0xFFFF`` 分页地址空间）一直是对的，错的只有归类。
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(
            f"{name} 必须是整数，收到 {type(value).__name__}: {value!r}",
            context={"field": name, "value": value},
        )
    if minimum is not None and value < minimum:
        raise ValidationError(
            f"{name}={value} 小于下限 {minimum}",
            context={"field": name, "value": value, "minimum": minimum},
        )
    if maximum is not None and value > maximum:
        raise ValidationError(
            f"{name}={value} 超过上限 {maximum}",
            context={"field": name, "value": value, "maximum": maximum},
        )
    return value


def _require_output_format(value: Any) -> str:
    if not isinstance(value, str) or value not in _OUTPUT_FORMATS:
        raise ValidationError(
            f"未知输出格式 {value!r}；可选 {sorted(_OUTPUT_FORMATS)}",
            context={"as_format": value, "allowed_formats": sorted(_OUTPUT_FORMATS)},
        )
    return value


def _normalize_symbols(symbols: Any, *, field: str = "symbols") -> list[str]:
    if isinstance(symbols, str):
        return [symbols]
    if isinstance(symbols, (bytes, bytearray, memoryview, Mapping)):
        raise ValidationError(
            f"{field} 必须是字符串或字符串 Sequence，收到 {type(symbols).__name__}",
            context={"field": field, "value_type": type(symbols).__name__},
        )
    if not isinstance(symbols, Sequence):
        raise ValidationError(
            f"{field} 必须是字符串或字符串 Sequence，收到 {type(symbols).__name__}",
            context={"field": field, "value_type": type(symbols).__name__},
        )
    items = list(symbols)
    for index, symbol in enumerate(items):
        if not isinstance(symbol, str):
            raise ValidationError(
                f"{field}[{index}] 必须是字符串，收到 {type(symbol).__name__}",
                context={"field": field, "index": index, "value_type": type(symbol).__name__},
            )
    return items


def _require_yyyymmdd(name: str, value: Any) -> int:
    day = _require_int(name, value, minimum=19000101, maximum=21001231)
    text = f"{day:08d}"
    try:
        _dt.datetime.strptime(text, "%Y%m%d")
    except ValueError as exc:
        raise ValidationError(
            f"{name} 不是合法 YYYYMMDD 日期: {day}",
            context={"field": name, "value": day},
            cause=exc,
        ) from exc
    return day


def _encode_gbk_field(name: str, value: Any, *, max_bytes: int) -> bytes:
    if not isinstance(value, str) or not value:
        raise ValidationError(f"{name} 必须是非空字符串，收到 {value!r}", context={"field": name})
    if "\x00" in value:
        raise ValidationError(f"{name} 不允许包含 NUL", context={"field": name})
    try:
        raw = value.encode("gbk", errors="strict")
    except UnicodeEncodeError as exc:
        raise ValidationError(
            f"{name} 无法无损编码为 GBK: {value!r}",
            context={"field": name},
            cause=exc,
        ) from exc
    if len(raw) > max_bytes:
        raise ValidationError(
            f"{name} GBK 长度 {len(raw)} 超过协议上限 {max_bytes} 字节",
            context={"field": name, "encoded_bytes": len(raw), "maximum": max_bytes},
        )
    return raw.ljust(max_bytes, b"\x00")


def _standard_market_id(market: Any) -> int:
    if isinstance(market, str):
        key = market.strip().lower()
        if key in _PREFIX_MARKET:
            return _PREFIX_MARKET[key]
        if key in _MARKET_IDS_BY_TEXT:
            return _MARKET_IDS_BY_TEXT[key]
        raise ValidationError(
            f"未知标准市场 {market!r}；可选 {'/'.join(sorted(_PREFIX_MARKET))} "
            f"或 {'/'.join(sorted(_MARKET_IDS_BY_TEXT))}",
            context={"market": market},
        )
    return _require_int(
        "market",
        market,
        minimum=min(_PREFIX_MARKET.values()),
        maximum=max(_PREFIX_MARKET.values()),
    )


def split_symbol(symbol: str) -> tuple[int, str]:
    market, code = to_tdx_market(symbol)
    if market not in (0, 1):
        # P0-4：BJ（market=2）在 symbol-based 7709 请求上未验证——这是调用方
        # 入参越界，不是服务器/协议故障：过去抛 ParseError（ProtocolError 子类，
        # default_advice 可重试 + 建议换主站），错误归类连错两次（E3040/502）。
        # 现在归位 ValidationError（E1010 / 422 / 不可重试），与第 25 轮 G34 同一口径。
        raise ValidationError(
            f"symbol-based 7709 request 尚未验证 market={market}；当前只允许 SZ/SH",
            context={
                "symbol": symbol,
                "market": market,
                "verified_markets": [0, 1],
                "provider_switch_allowed": False,
            },
        )
    return market, code


#: 规范周期 → 7709 K 线 category 编号：**协议号**只有这一处手写。
_CANONICAL_TO_CATEGORY: dict[str, int] = {
    "1min": KlineCategory.MIN_1,
    "5min": KlineCategory.MIN_5,
    "15min": KlineCategory.MIN_15,
    "30min": KlineCategory.MIN_30,
    "60min": KlineCategory.HOUR_1,
    "day": KlineCategory.DAY,
    "week": KlineCategory.WEEK,
    "month": KlineCategory.MONTH,
    "season": KlineCategory.SEASON,
    "year": KlineCategory.YEAR,
}

#: 公开拼写 → category：由 :mod:`atst.domain.period` 那份唯一词表派生。
#: 此前这里是 24 个手写字面量，与域内规范表**各抄一份别名**，实测分叉出 15 个拼写
#: （``Client.bars(period="1y")`` 当场被拒，而经 ``normalize_bar_period`` 的
#: 运行期路径接受同一写法）。派生之后两条路径的接受集必然相同，由
#: ``tests/architecture/test_period_vocabulary_gates.py`` 钉住。
_PERIOD_TO_CATEGORY: dict[str, int] = {
    **{alias: _CANONICAL_TO_CATEGORY[canon] for alias, canon in PERIOD_ALIASES.items()},
    **_CANONICAL_TO_CATEGORY,
}


def period_to_category(period: str) -> int:
    if not isinstance(period, str) or not period.strip():
        raise ValidationError(
            f"period 必须是非空字符串，收到 {period!r}", context={"period": period}
        )
    key = period.strip().lower()
    if key.isdigit():
        category = int(key)
        if category not in KlineCategory.NAMES:
            raise ValidationError(
                f"未知 K 线 category={category}；可选 {sorted(KlineCategory.NAMES)}",
                context={"period": period, "category": category},
            )
        return category
    if key not in _PERIOD_TO_CATEGORY:
        raise ValidationError(
            f"未知周期: {period!r}（可选 {sorted(_PERIOD_TO_CATEGORY)}）",
            context={"period": period},
        )
    return _PERIOD_TO_CATEGORY[key]


def _row_to_bar(row: Mapping[str, Any]) -> Bar:
    return Bar(
        datetime=row.get("datetime", ""),
        open=row.get("open", 0.0),
        high=row.get("high", 0.0),
        low=row.get("low", 0.0),
        close=row.get("close", 0.0),
        volume=int(row.get("volume", 0) or 0),
        amount=row.get("amount", 0.0),
        extra={
            key: value
            for key, value in row.items()
            if key not in ("datetime", "open", "high", "low", "close", "volume", "amount")
        },
    )


def _row_to_quote(row: Mapping[str, Any]) -> Quote:
    return Quote(
        code=str(row.get("code", "")),
        price=row.get("price", 0.0),
        last_close=row.get("last_close", 0.0),
        open=row.get("open", 0.0),
        high=row.get("high", 0.0),
        low=row.get("low", 0.0),
        volume=int(row.get("volume", 0) or 0),
        amount=row.get("amount", 0.0),
        bid=list(row.get("bid", []) or []),
        ask=list(row.get("ask", []) or []),
        extra=dict(row.get("extra", {}) or {}),
    )


def _row_to_capital(row: Mapping[str, Any]) -> CapitalChange:
    return to_capital_changes([row])[0]


# --------------------------------------------------------------------------- #
# 解析行 → 领域模型的显式转换器表（P2-5c，与 runtime/bindings.DIRECT_BINDINGS 同风格）
# --------------------------------------------------------------------------- #
@dataclass(frozen=True, slots=True)
class RowConverter:
    """一条「L1 解析行 ``dict`` → 领域模型」的显式转换器登记项。"""

    #: 目标领域模型（表的身份键，同 DIRECT_BINDINGS 的 key 语义）
    model: type[Any]
    #: 转换函数本体（``atst.client`` 的 ``_row_to_*`` 名字保持可导入，
    #: ``tests/domain/test_finance.py`` 与 client/_mixin 的既有调用点不变）
    convert: Callable[[Mapping[str, Any]], Any]

    @property
    def key(self) -> type[Any]:
        return self.model


#: 解析器输出的 ``list[dict]`` 与领域模型之间全部手工转换都登记在这张表里：
#: 新增转换面（例如 golden 锁定命令直接产出领域模型）只加一行登记项，
#: 不再散落新的 ``_row_to_*`` 自由函数。
ROW_CONVERTERS: tuple[RowConverter, ...] = (
    RowConverter(Bar, _row_to_bar),
    RowConverter(Quote, _row_to_quote),
    RowConverter(CapitalChange, _row_to_capital),
)

_ROW_CONVERTERS_BY_MODEL: dict[type[Any], Callable[[Mapping[str, Any]], Any]] = {
    item.key: item.convert for item in ROW_CONVERTERS
}


def _emit(items: Sequence[Any], as_format: OutputFormat):
    output_format = _require_output_format(as_format)
    if output_format == "dataframe":
        from ..domain.models import to_dataframe

        return to_dataframe(items)
    if output_format == "tuple":
        from ..domain.models import to_tuples

        return to_tuples(items)
    from ..domain.models import to_dicts

    return to_dicts(items)


_OFFLINE_FALLBACK_OK: frozenset[int] = frozenset({CMD["quotes_snapshot"]})
#: 结构化 API 发包前的「未验证布局」拦截表。
#:
#: 2026-10-21 深夜：``minute_today``(0x0537) 与 ``trade_today``(0x0FC5) 从这里
#: 移出——两条命令的请求体字节序（市场在前）与 leb128 记录布局都已被双市场
#: golden 样本 + 0x052D K 线交叉验证锁定（账本 ``verified=True`` / ``tier=L1``）。
#: 本表现在为空；保留常量与分支，是为了让「下一条布局未锁定的结构化命令」仍然
#: 有一个现成的拦截位，而不是等出事再新写一套。
_UNVERIFIED_STRUCTURED_BLOCK: frozenset[int] = frozenset()

#: P1-10（B5）：Goods/Ex/Mac 报价族的「experimental」拦截表。
#:
#: ``_bars_body`` / ``_quote_body`` 无条件抛错，使这五个公开方法是"调用即炸"的死 API。
#: 统一闸是 :func:`_guard_unverified_family`，摆在模板入口（符号解析之后、发包前）：
#: 符号身份错误（SymbolError）仍优先于本闸——判据
#: ``tests/client/test_inferred_request_fail_closed.py`` 钉了"身份先于布局"的次序。
#:
#: 名单本体在 :data:`atst.providers.UNVERIFIED_FAMILY_METHODS`：能力发现面要据此把这些
#: 能力标成 ``needs_verify``，两处必须读同一份，否则"发现面说 alive、调用即炸"会回潮。
_UNVERIFIED_FAMILY_METHODS: frozenset[str] = UNVERIFIED_FAMILY_METHODS


def _guard_offline(cmd: int) -> None:
    command = get_command(cmd)
    name = command.name if command is not None else f"0x{cmd:04X}"
    summary = command.summary if command is not None else ""
    label = f"{name}：{summary}" if summary else name
    if cmd in _UNVERIFIED_STRUCTURED_BLOCK:
        raise NotImplementedFeature(
            f"命令 0x{cmd:04X}（{label}）当前 parser/request 仍为 inferred，"
            "在真机 golden 锁定前不通过结构化 TdxClient API 发包",
            context={
                "cmd": cmd,
                "name": name,
                "summary": summary,
                "raw_transport_available": True,
                "provider_switch_allowed": False,
            },
        )
    if command is not None and command.status == STATUS_OFFLINE and cmd not in _OFFLINE_FALLBACK_OK:
        raise CommandOffline(
            f"命令 0x{cmd:04X}（{label}）多主站实测无响应，已在客户端 fail-fast"
            "（不再走超时重试链）；请改用替代命令，或参考 PROTOCOL_SPEC 对应条目",
            context={
                "cmd": cmd,
                "name": command.name,
                "summary": command.summary,
                "family": command.family,
            },
        )


def _guard_unverified_family(method: str) -> None:
    """P1-10（B5）：experimental 族方法在发包前的统一拦截（同 ``_guard_offline`` 形状）。

    这五个方法的请求布局尚未经过真机 golden 验证：过去调用方要在方法体深处
    （``_bars_body``/``_quote_body`` 抬头的一刻）才撞上 ``NotImplementedFeature``，
    工厂却照常导出。现在闸提前到模板入口（符号解析之后、任何 I/O 之前）：
    E9010 / HTTP 501 / 不可重试，context 里标 ``status="experimental"``。
    """
    if method not in _UNVERIFIED_FAMILY_METHODS:
        return
    raise NotImplementedFeature(
        f"{method} 是 experimental 方法：请求布局尚未经过真机 golden 验证，"
        "在布局锁定前不通过结构化 TdxClient API 发包；请改用 Web Provider 或 raw 传输面",
        context={
            "method": method,
            "status": "experimental",
            "commands": ["0x0104", "0x0105", "0x0202", "0x0203", "0x1301"],
            "raw_transport_available": True,
            "provider_switch_allowed": False,
        },
    )


def _bars_body(market: int, code: str, category: int, start: int, count: int) -> bytes:
    del market, code, category, start, count
    raise NotImplementedFeature(
        "EXTENDED/GOODS bars request layout 尚未经过真机 golden 验证；已停止发送旧的标准 0x052D body",
        context={
            "commands": ["0x0104", "0x0202"],
            "expected_inferred_length": 12,
            "provider_switch_allowed": False,
        },
    )


def _quote_body(code: str, market: int) -> bytes:
    del code, market
    raise NotImplementedFeature(
        "EXTENDED/GOODS/MAC quote request layout 尚未经过真机 golden 验证；已停止发送推断 body",
        context={
            "commands": ["0x0105", "0x0203", "0x1301"],
            "provider_switch_allowed": False,
        },
    )
