# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""Canonical v13 MCP tool manifest.

Tier-A keeps ergonomic dedicated tools.  Every migrated capability is also
reachable through ``query_capability`` and therefore shares the same Client /
QuerySpec / UnifiedRuntime execution chain.

P2-6/L3：流式（subscribe/unsubscribe/list + push 推送帧）只在 WS 面提供
（``serve_runtime_ws``）；MCP 面没有流式入口——MCP 工具是一次性请求-响应调用，
没有可挂推送帧的持久连接。需要实时推送的 MCP 客户端请走 WS 面（或 CLI/Python 的
``Client.stream``）。
"""

from __future__ import annotations

from ._common import MAX_BARS_COUNT, MAX_PAGE, ToolSpec, _int_prop, _list_of_strings, _str_prop
from ._tools_impl import (
    _h_capabilities,
    _h_get_bars,
    _h_get_minute_today,
    _h_get_quote,
    _h_get_quotes,
    _h_get_security_count,
    _h_get_security_list,
    _h_get_snapshot,
    _h_get_trades,
    _h_query_capability,
)

__all__ = ["TOOLS", "_TOOLS_BY_NAME"]

_PROVIDER = _str_prop(
    "Canonical Provider id; defaults to the capability's canonical Provider where omitted."
)
#: 与 HTTP 查询串、WS ``params``、CLI ``--fallback`` 同一个旋钮、同一条解析
#: （:meth:`atst.runtime.orchestration.FallbackPolicy.from_wire`）。此前只有 MCP 没有它，
#: 所以同一个「这家失败就换」的请求在三张面上能提、在面向模型的那张面上提不出来。
_FALLBACK = _str_prop("Comma-separated ordered Provider list for cross-Provider fallback.")
#: ``strict`` 旋钮：bars 与 quotes 共用同一份描述（四面同一条判据——
#: ``tests/architecture/test_face_exposure_projection.py`` 要求一个旋钮要么四面都能推、
#: 要么一面都不挂）。
_STRICT = {
    "type": "boolean",
    "description": (
        "Fail the call when the result carries any data-integrity "
        "warning instead of returning it for the caller to self-check."
    ),
    "default": False,
}

TOOLS: list[ToolSpec] = [
    ToolSpec(
        name="capabilities",
        description=(
            "List all migrated capability names and their Providers/channels through the "
            "canonical Client runtime. Same data as CLI `capabilities`, HTTP `/v13/capabilities` "
            "and WS `runtime.capabilities`; call this before `query_capability` to discover names. "
            "Pass `capability` to get that capability's parameter contract (JSON Schema) instead "
            "of the name list. Streaming (subscribe/unsubscribe/list plus server-pushed frames) is "
            "WebSocket-only: this MCP surface has no stream entry point (P2-6/L3)."
        ),
        inputSchema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "query": _str_prop(
                    "Optional case-insensitive substring filter over capability names."
                ),
                "capability": _str_prop(
                    "Optional capability name; when set, return its parameter schema."
                ),
            },
        },
        handler=_h_capabilities,
    ),
    ToolSpec(
        name="query_capability",
        description="Execute any migrated v13 business capability through the canonical Client runtime.",
        inputSchema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "capability": _str_prop("Migrated capability name."),
                "provider": _PROVIDER,
                "channel": _str_prop("Exact canonical channel; normally omitted."),
                "args": {"type": "array", "items": {}},
                "kwargs": {"type": "object", "additionalProperties": True},
                "currentness": _str_prop("auto/live/historical/business."),
            },
            "required": ["capability"],
        },
        handler=_h_query_capability,
    ),
    ToolSpec(
        name="get_bars",
        description="Fetch canonical historical bars through the v13 Client runtime.",
        inputSchema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "symbol": _str_prop("Security symbol."),
                "provider": _PROVIDER,
                "fallback": _FALLBACK,
                "period": _str_prop("Canonical bar period."),
                "count": _int_prop(
                    "Number of bars.", default=320, minimum=1, maximum=MAX_BARS_COUNT
                ),
                "start": _int_prop("Pagination offset.", default=0, minimum=0, maximum=MAX_PAGE),
                "adjustment": _str_prop("Adjustment mode when supported."),
                "currentness": _str_prop(
                    "Freshness contract: live / historical / business / auto."
                ),
                "strict": _STRICT,
                "start_date": _str_prop(
                    "Inclusive range start (YYYY-MM-DD). The wire protocol only walks "
                    "backwards by count, so the range is cut from the fetched page: if "
                    "that page does not reach back to start_date the result carries a "
                    "bars_range_uncovered caveat (a failure under strict)."
                ),
                "end_date": _str_prop("Inclusive range end (YYYY-MM-DD)."),
            },
            "required": ["symbol"],
        },
        handler=_h_get_bars,
    ),
    ToolSpec(
        name="get_quote",
        description="Fetch one live quote through the v13 Client runtime.",
        inputSchema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "symbol": _str_prop("Security symbol."),
                "provider": _PROVIDER,
                "fallback": _FALLBACK,
                "strict": _STRICT,
            },
            "required": ["symbol"],
        },
        handler=_h_get_quote,
    ),
    ToolSpec(
        name="get_quotes",
        description="Fetch live quotes through the v13 Client runtime.",
        inputSchema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "symbols": _list_of_strings("Security symbols."),
                "provider": _PROVIDER,
                "fallback": _FALLBACK,
                "strict": _STRICT,
            },
            "required": ["symbols"],
        },
        handler=_h_get_quotes,
    ),
    ToolSpec(
        name="get_snapshot",
        description="Fetch the canonical TDX snapshot composed from live quote plus bar context; it does not claim orderbook depth.",
        inputSchema={
            "type": "object",
            "additionalProperties": False,
            "properties": {"symbol": _str_prop("Security symbol."), "provider": _PROVIDER},
            "required": ["symbol"],
        },
        handler=_h_get_snapshot,
    ),
    ToolSpec(
        name="get_minute_today",
        description=(
            "Intraday minute series for one trading day. Defaults to an operational web provider "
            "(currently tencent); explicit provider='tdx' is verified L1 (0x0537 leb128 "
            "base-plus-delta, golden-locked 2026-10-22)."
        ),
        inputSchema={
            "type": "object",
            "additionalProperties": False,
            "properties": {"symbol": _str_prop("Security symbol."), "provider": _PROVIDER},
            "required": ["symbol"],
        },
        handler=_h_get_minute_today,
    ),
    ToolSpec(
        name="get_trades",
        description=(
            "Tick-by-tick trades for one trading day. Defaults to an operational web provider "
            "(currently tencent); explicit provider='tdx' is verified L1 (0x0FC5 leb128 with "
            "cumulative price, golden-locked 2026-10-22); baidu/tencent also provide ticks."
        ),
        inputSchema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "symbol": _str_prop("Security symbol."),
                "provider": _PROVIDER,
                "start": _int_prop("Pagination offset.", default=0, minimum=0, maximum=MAX_PAGE),
                "count": _int_prop(
                    "Number of rows; zero means provider default.",
                    default=0,
                    minimum=0,
                    maximum=MAX_BARS_COUNT,
                ),
            },
            "required": ["symbol"],
        },
        handler=_h_get_trades,
    ),
    ToolSpec(
        name="get_security_count",
        description="Fetch canonical security count for a market.",
        inputSchema={
            "type": "object",
            "additionalProperties": False,
            "properties": {"market": _str_prop("Market id/prefix."), "provider": _PROVIDER},
        },
        handler=_h_get_security_count,
    ),
    ToolSpec(
        name="get_security_list",
        description=(
            "Offline: 0x044D is registered offline (multi-host measured, no response), so "
            "the client fail-fasts with CommandOffline before sending; no other provider "
            "declares a security catalog page."
        ),
        inputSchema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "market": _str_prop("Market id/prefix."),
                "provider": _PROVIDER,
                "start": _int_prop("Pagination offset.", default=0, minimum=0, maximum=MAX_PAGE),
            },
        },
        handler=_h_get_security_list,
    ),
]

_TOOLS_BY_NAME = {tool.name: tool for tool in TOOLS}
