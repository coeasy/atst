# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""Argument parser for the v13 Client-first CLI.

v15 Phase 3 consolidation: all command handlers (v13 Client-backed ``cmd_*``
and legacy ``_cmd_*`` migrated from the former ``cmds_*.py`` modules) are
imported from :mod:`atst.cli.runtime_commands` and wired here. P2-3（F-5/M7）
把实现按域拆进 ``atst/cli/cmds_*.py``，``runtime_commands`` 保留 re-export shim，
本模块的既有 import 不变。Business routing is forbidden in the CLI; the CLI
is a thin transport adapter.
"""

from __future__ import annotations

import argparse

from .._version import __version__
from ..protocol.commands import Family
from .runtime_commands import (
    _cmd_adjusted_bars,
    _cmd_all_market,
    _cmd_baidu,
    _cmd_blocks,
    _cmd_changes,
    _cmd_daily_enriched,
    _cmd_f10,
    _cmd_feedback,
    _cmd_fund,
    _cmd_goods,
    _cmd_hosts_audit,
    _cmd_hosts_discover,
    _cmd_hosts_list,
    _cmd_hosts_scan,
    _cmd_hot,
    _cmd_index,
    _cmd_list,
    _cmd_margin,
    _cmd_minute_klines,
    _cmd_probe,
    _cmd_quotes_snapshot,
    _cmd_sector_flow,
    _cmd_serve,
    _cmd_server_test,
    _cmd_universe,
    cmd_bars,
    cmd_capabilities,
    cmd_minute,
    cmd_query,
    cmd_quotes,
    cmd_schema,
    cmd_security_count,
    cmd_security_list,
    cmd_snapshot,
    cmd_stream,
    cmd_trades,
    cmd_version,
)

__all__ = ["build_parser"]

#: Canonical 5 protocol families the audit subcommand may target. Kept in sync
#: with ``atst.tools.host_audit._FAMILIES`` without importing the audit stack
#: at CLI parse time.
_AUDIT_FAMILIES = (
    Family.STANDARD,
    Family.EXTENDED,
    Family.MAC,
    Family.GOODS,
    Family.F10,
)


def _provider_args(
    parser: argparse.ArgumentParser,
    *,
    fallback: bool = False,
    default_provider: str | None = "tdx",
) -> None:
    parser.add_argument("--provider", default=None if fallback else default_provider)
    if fallback:
        parser.add_argument(
            "--fallback", help="explicit comma-separated Provider order, e.g. tdx,tencent,sina"
        )
    # ``--host`` pins the server pool for this invocation; absent means
    # ``[hosts] servers`` from the config surface (or the built-in pool).
    parser.add_argument(
        "--host", action="append", default=[], help="explicit host:port overrides (repeatable)"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="atst", description="atst v13 Provider-first market-data client"
    )
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("version", help="show package version")
    p.set_defaults(func=cmd_version)

    p = sub.add_parser("capabilities", help="list or search v13 business capabilities")
    p.add_argument("--search", "-q", dest="query", default="", metavar="KEYWORD")
    p.add_argument("--status", metavar="STATUS")
    p.add_argument("--provider", metavar="PROVIDER")
    p.add_argument("--describe", metavar="CAPABILITY")
    p.add_argument("--limit", type=int, default=50)
    p.set_defaults(func=cmd_capabilities)

    p = sub.add_parser("schema", help="show the parameter contract of one capability (JSON Schema)")
    p.add_argument("capability")
    p.add_argument("--provider", metavar="PROVIDER")
    p.add_argument("--channel", metavar="CHANNEL")
    p.set_defaults(func=cmd_schema)

    p = sub.add_parser("query", help="execute any migrated v13 capability")
    p.add_argument("capability")
    p.add_argument("--provider")
    p.add_argument("--channel")
    p.add_argument(
        "--currentness", default="business", choices=("auto", "live", "historical", "business")
    )
    p.add_argument(
        "--args", dest="args_json", default="[]", help="JSON array of positional arguments"
    )
    p.add_argument(
        "--kwargs", dest="kwargs_json", default="{}", help="JSON object of keyword arguments"
    )
    p.set_defaults(func=cmd_query)

    p = sub.add_parser("quotes", help="query live quotes")
    p.add_argument("symbols", nargs="+")
    _provider_args(p, fallback=True)
    p.add_argument(
        "--strict",
        action="store_true",
        help="解析器自校验发现字段漂移的标的直接失败（仅 tdx 路径生效），不返回可疑行情",
    )
    p.set_defaults(func=cmd_quotes)

    p = sub.add_parser("bars", help="query historical bars")
    p.add_argument("symbol")
    _provider_args(p, fallback=True)
    p.add_argument("--period", default="day")
    p.add_argument("--count", type=int, default=320)
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--adjustment", default="")
    #: 日期区间（闭区间，YYYY-MM-DD）：协议只有"往回数 count 根"这一种游标，
    #: 区间在取回的那一页上裁；盖不住起点时会带一条 bars_range_uncovered 告警。
    p.add_argument("--start-date", default="")
    p.add_argument("--end-date", default="")
    p.add_argument("--currentness", default="historical")
    p.add_argument(
        "--strict",
        action="store_true",
        help="结果带任何数据完整性瑕疵时直接失败，而不是返回后靠调用方自查",
    )
    p.set_defaults(func=cmd_bars)

    p = sub.add_parser("snapshot", help="query canonical market snapshot")
    p.add_argument("symbol")
    _provider_args(p)
    p.set_defaults(func=cmd_snapshot)

    p = sub.add_parser("minute", help="query intraday minute data")
    p.add_argument("symbol")
    _provider_args(p, default_provider=None)
    p.set_defaults(func=cmd_minute)

    p = sub.add_parser("trades", help="query intraday trades/ticks")
    p.add_argument("symbol")
    _provider_args(p, default_provider=None)
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--count", type=int, default=0)
    p.set_defaults(func=cmd_trades)

    p = sub.add_parser("security-count", help="query security count")
    _provider_args(p)
    p.add_argument("--market", default="0")
    p.set_defaults(func=cmd_security_count)

    p = sub.add_parser("security-list", help="query security catalog")
    _provider_args(p)
    p.add_argument("--market", default="0")
    p.add_argument("--start", type=int, default=0)
    p.set_defaults(func=cmd_security_list)

    p = sub.add_parser("stream", help="stream live quotes using Stateful streaming")
    p.add_argument("symbols", nargs="+")
    _provider_args(p)
    p.add_argument("--interval", type=float, default=1.0)
    p.add_argument("--diff-only", dest="diff", action="store_true")
    p.add_argument("--max-queue", type=int, default=1024)
    p.add_argument("--timeout", type=float, default=None)
    p.add_argument(
        "--seconds", type=float, default=10.0, help="订阅保持时长（秒），到点自动停；默认 10"
    )
    p.set_defaults(func=cmd_stream)

    # --- hosts / transport (migrated from cmds_hosts.py) ---

    hosts_p = sub.add_parser("hosts", help="主站管理（巡检/测速/列表）")
    hosts_p.add_argument("--timeout", type=float, default=5.0)
    hosts_p.add_argument("--hosts-file", default=None)
    hosts_p.add_argument("--quiet", action="store_true")
    hosts_p.add_argument("--strict", action="store_true")
    hosts_sub = hosts_p.add_subparsers(dest="hosts_command", required=True)

    audit_p = hosts_sub.add_parser("audit", help="5 族主站巡检")
    audit_p.add_argument(
        "--family",
        action="append",
        default=[],
        choices=_AUDIT_FAMILIES,
        help="要巡检的协议族；可多次指定；默认全部 5 族",
    )
    audit_p.add_argument("--timeout", type=float, default=argparse.SUPPRESS)
    audit_p.add_argument("--samples", type=int, default=3)
    audit_p.add_argument("--workers", type=int, default=16)
    audit_p.add_argument("--report", default="./host_audit_report.json")
    audit_p.add_argument("--markdown", default=None)
    audit_p.add_argument("--ranking-file", default="~/.atst/server_ranking.json")
    audit_p.add_argument("--no-save-ranking", action="store_true")
    # ``--strict`` / ``--quiet`` are also accepted at the ``hosts`` group level.
    # Re-declaring them on ``audit`` keeps the natural ``hosts audit --strict``
    # spelling working (argparse only parses group-level options before the
    # subcommand token).
    audit_p.add_argument("--strict", action="store_true")
    audit_p.add_argument("--quiet", action="store_true")
    audit_p.set_defaults(func=_cmd_hosts_audit)

    # ``hosts list`` / ``hosts scan`` are first-class operators of the same
    # subcommand group; dropping them from the parser (while their handlers
    # stayed in ``runtime_commands``) silently removed a supported surface.
    # 两条都只覆盖 ``quotation``（STANDARD）族——排名文件也只记这一族。其余四族
    # 的巡检走 ``hosts audit --family``；help 里必须写出来，否则 "共 N 台主站"
    # 会被读成"全部主站"。
    list_p = hosts_sub.add_parser(
        "list", help="查看当前生效的主站池（quotation 族；其余四族见 hosts audit）"
    )
    # 故意**不**给 ``list`` 加 ``--timeout``：这条命令只读排名文件、不建连，超时参数
    # 没有任何可作用的对象。留一个被忽略的 flag 比不给更糟——用户会以为它在探活。
    list_p.add_argument("--ranking-file", default="~/.atst/server_ranking.json")
    list_p.set_defaults(func=_cmd_hosts_list)

    scan_p = hosts_sub.add_parser(
        "scan", help="并发测速候选池并写入排名文件（quotation 族；其余四族见 hosts audit）"
    )
    scan_p.add_argument("--timeout", type=float, default=argparse.SUPPRESS)
    # 候选池 = 内置池 ∪ 排名 extras，实测可达 70+ 台；并发度与采样次数必须可调，
    # 否则弱网/CI 上只能吃 16 并发 × 1 次的默认值，跑不完就被当成"不可达"。
    scan_p.add_argument("--workers", type=int, default=16, help="并发探测数（默认 16）")
    scan_p.add_argument("--samples", type=int, default=1, help="每台采样次数，取最小值（默认 1）")
    scan_p.add_argument("--ranking-file", default="~/.atst/server_ranking.json")
    scan_p.set_defaults(func=_cmd_hosts_scan)

    discover_p = hosts_sub.add_parser(
        "discover",
        help="发现候选主站（本机 connect.cfg / 开源清单），实测通过后写排名（quotation 族）",
    )
    discover_p.add_argument(
        "--source",
        action="append",
        default=[],
        choices=("tdx-install", "gotdx", "mootdx", "pytdx", "file"),
        help="候选来源；可多次指定；默认 tdx-install（本机安装的 connect.cfg）",
    )
    discover_p.add_argument("--path", default=None, help="connect.cfg 或候选文件路径")
    discover_p.add_argument(
        "--url", default=None, help="覆盖来源地址（--source file 时可直接给 URL）"
    )
    discover_p.add_argument("--family", default=Family.STANDARD, choices=_AUDIT_FAMILIES)
    discover_p.add_argument("--timeout", type=float, default=2.0, help="单台探测超时（秒）")
    discover_p.add_argument("--samples", type=int, default=1)
    discover_p.add_argument("--workers", type=int, default=16)
    discover_p.add_argument("--ranking-file", default="~/.atst/server_ranking.json")
    discover_p.add_argument("--dry-run", action="store_true", help="实测但不写排名")
    discover_p.add_argument("--no-verify", action="store_true", help="只列候选，不联网探测")
    discover_p.add_argument("--report", default="./host_discover_report.json")
    discover_p.add_argument("--json", action="store_true", help="以 JSON 输出报告")
    discover_p.add_argument("--quiet", action="store_true")
    discover_p.set_defaults(func=_cmd_hosts_discover)

    st_p = sub.add_parser("server-test", help="主站连通性测速")
    st_p.add_argument("--timeout", type=float, default=5.0)
    st_p.set_defaults(func=_cmd_server_test)

    serve_p = sub.add_parser("serve", help="启动 HTTP 行情网关（--ws 同时拉起 WS JSON-RPC 面）")
    serve_p.add_argument("--port", type=int, default=None)
    serve_p.add_argument("--bind", default=None)
    # P2-3（F-6/M8）：WS 是四张交付面里唯一没有 CLI 入口的一张；--ws 让同一进程
    # 同时拉起 HTTP 与 WS 两个面，两面对同一个 Client 取数。
    serve_p.add_argument(
        "--ws",
        action="store_true",
        help="同时拉起 WebSocket JSON-RPC 面（ws://<bind>:<ws-port>/v13/ws）；缺省仅 HTTP",
    )
    #: WS 运维面（P1-11）：端口与 HTTP 分开配置，鉴权/TLS 默认关闭以保持既有部署兼容。
    serve_p.add_argument("--ws-port", type=int, default=8765, help="WS 监听端口（默认 8765）")
    serve_p.add_argument("--ws-token", default=None, help="可选：WS 握手令牌（Bearer 或 ?token=）")
    serve_p.add_argument("--ws-tls-cert", default=None, help="可选：WS TLS 证书（PEM）")
    serve_p.add_argument("--ws-tls-key", default=None, help="可选：WS TLS 私钥（PEM）")
    serve_p.set_defaults(func=_cmd_serve)

    # --- feedback (migrated from cmds_hosts.py) ---

    fb_p = sub.add_parser("feedback", help="反馈上报")
    fb_sub = fb_p.add_subparsers(dest="feedback_command", required=True)
    fb_submit = fb_sub.add_parser("submit", help="提交反馈")
    fb_submit.add_argument("--message", required=True)
    fb_submit.add_argument("--endpoint", default=None)
    fb_submit.add_argument("--store-dir", default=None)
    fb_stats = fb_sub.add_parser("stats", help="本地统计")
    fb_stats.add_argument("--json", action="store_true")
    fb_p.set_defaults(func=_cmd_feedback)

    # --- probe (migrated from cmds_hosts.py) ---

    probe_p = sub.add_parser("probe", help="未知命令主动探测")
    probe_p.add_argument("cmd")
    probe_p.add_argument("--market", type=int, default=0)
    probe_p.add_argument("--code", default="")
    probe_p.add_argument("--rate-limit", type=float, default=1.0)
    probe_p.add_argument("--archive-dir", default=None)
    probe_p.add_argument("--allow-trading-hours", action="store_true")
    probe_p.add_argument("--timeout", type=float, default=None)
    probe_p.add_argument("--json", action="store_true")
    probe_p.set_defaults(func=_cmd_probe)

    # --- web / facade (migrated from cmds_web.py) ---

    ch_p = sub.add_parser("changes", help="盘中异动池")
    ch_p.add_argument("--types", default="")
    ch_p.add_argument("--page", type=int, default=1)
    ch_p.add_argument("--size", type=int, default=30)
    ch_p.add_argument("--json", action="store_true")
    ch_p.set_defaults(func=_cmd_changes)

    hot_p = sub.add_parser("hot", help="股吧个股人气榜")
    hot_p.add_argument("--page", type=int, default=1)
    hot_p.add_argument("--size", type=int, default=30)
    hot_p.add_argument("--json", action="store_true")
    hot_p.set_defaults(func=_cmd_hot)

    mg_p = sub.add_parser("margin", help="融资融券明细")
    mg_p.add_argument("symbol")
    mg_p.add_argument("--days", type=int, default=30)
    mg_p.add_argument("--timeout", type=float, default=None)
    mg_p.add_argument("--json", action="store_true")
    mg_p.set_defaults(func=_cmd_margin)

    sf_p = sub.add_parser("sector-flow", help="板块资金流")
    sf_p.add_argument("--board", default="industry")
    sf_p.add_argument("--sort", default="main_net")
    sf_p.add_argument("--limit", type=int, default=50)
    sf_p.add_argument("--timeout", type=float, default=None)
    sf_p.add_argument("--json", action="store_true")
    sf_p.set_defaults(func=_cmd_sector_flow)

    ab_p = sub.add_parser("adjusted-bars", help="复权 K 线")
    ab_p.add_argument("symbol")
    ab_p.add_argument("--method", default="qfq")
    ab_p.add_argument("--period", default="day")
    ab_p.add_argument("--count", type=int, default=320)
    ab_p.add_argument(
        "--start",
        type=int,
        default=0,
        help="从最新往回跳过的根数（与 --count 配合做分段）",
    )
    ab_p.add_argument(
        "--provider",
        default="tdx",
        help="取**未复权**原始 K 线的 Provider（复权事件源另由 --event-source 决定）",
    )
    ab_p.add_argument(
        "--event-source",
        default="eastmoney",
        choices=("eastmoney", "tdx"),
        help="除权除息事件来源；tdx（0x000F）布局未锁定，会被当场拒绝",
    )
    ab_p.add_argument(
        "--anchor-date",
        default=None,
        help="定点复权锚点（--method fixed 时必填，YYYY-MM-DD）",
    )
    ab_p.add_argument("--timeout", type=float, default=None)
    ab_p.add_argument("--json", action="store_true")
    ab_p.set_defaults(func=_cmd_adjusted_bars)

    de_p = sub.add_parser("daily-enriched", help="宽表日线（K 线 + 估值 + 派生列）")
    de_p.add_argument("symbol")
    de_p.add_argument("--count", type=int, default=250)
    de_p.add_argument("--start", type=int, default=0)
    de_p.add_argument("--adjust", default="none", choices=("none", "qfq", "hfq"))
    de_p.add_argument("--provider", default="tdx")
    de_p.add_argument(
        "--event-source",
        default="eastmoney",
        choices=("eastmoney", "tdx"),
        help="除权除息事件来源（--adjust 非 none 时才有意义）；tdx 布局未锁定，会被当场拒绝",
    )
    de_p.add_argument("--timeout", type=float, default=None)
    de_p.add_argument("--json", action="store_true")
    de_p.set_defaults(func=_cmd_daily_enriched)

    am_p = sub.add_parser("all-market", help="全市场行情摘要")
    am_p.add_argument("--node", default="hs_a")
    am_p.add_argument("--source", default="sina")
    am_p.add_argument("--page-size", type=int, default=80)
    am_p.add_argument("--max-pages", type=int, default=None)
    am_p.add_argument("--timeout", type=float, default=None)
    am_p.add_argument("--json", action="store_true")
    am_p.set_defaults(func=_cmd_all_market)

    mk_p = sub.add_parser("minute-klines", help="分钟 K 线")
    mk_p.add_argument("symbol")
    mk_p.add_argument("--period", default="5min")
    mk_p.add_argument("--count", type=int, default=240)
    mk_p.add_argument("--timeout", type=float, default=None)
    mk_p.add_argument("--json", action="store_true")
    mk_p.set_defaults(func=_cmd_minute_klines)

    bd_p = sub.add_parser("baidu", help="百度财经源")
    bd_p.add_argument("symbol")
    bd_p.add_argument("--kind", default="kline", choices=("kline", "minute", "ticks", "quote"))
    bd_p.add_argument("--period", default="day")
    bd_p.add_argument("--count", type=int, default=320)
    bd_p.add_argument("--end-time", type=int, default=None)
    bd_p.add_argument("--limit", type=int, default=200)
    bd_p.add_argument("--timeout", type=float, default=None)
    bd_p.add_argument("--json", action="store_true")
    bd_p.set_defaults(func=_cmd_baidu)

    fund_p = sub.add_parser("fund", help="基金净值/估值/列表")
    fund_sub = fund_p.add_subparsers(dest="action", required=True)
    fund_nav = fund_sub.add_parser("nav", help="基金历史净值")
    fund_nav.add_argument("code", nargs="?")
    fund_nav.add_argument("--page-size", type=int, default=100)
    fund_nav.add_argument("--page-index", type=int, default=1)
    # 组级 ``--timeout`` 只有写在叶子之前才生效；``SUPPRESS`` 的再声明让自然的
    # ``fund nav 000001 --timeout 5`` 也能用，且不覆盖组里已经解析到的值。
    fund_nav.add_argument("--timeout", type=float, default=argparse.SUPPRESS)
    fund_nav.add_argument("--json", action="store_true")
    fund_est = fund_sub.add_parser("estimate", help="基金盘中估值")
    fund_est.add_argument("code", nargs="?")
    fund_est.add_argument("--timeout", type=float, default=argparse.SUPPRESS)
    fund_est.add_argument("--json", action="store_true")
    fund_list = fund_sub.add_parser("list", help="基金代码列表")
    fund_list.add_argument("--timeout", type=float, default=argparse.SUPPRESS)
    fund_list.add_argument("--json", action="store_true")
    fund_p.add_argument("--timeout", type=float, default=None)
    fund_p.set_defaults(func=_cmd_fund)

    idx_p = sub.add_parser("index", help="指数成分股")
    idx_sub = idx_p.add_subparsers(dest="action", required=True)
    idx_const = idx_sub.add_parser("constituents", help="指数成分股清单")
    idx_const.add_argument("code", nargs="?")
    idx_const.add_argument("--timeout", type=float, default=argparse.SUPPRESS)
    idx_const.add_argument("--json", action="store_true")
    idx_p.add_argument("--timeout", type=float, default=None)
    idx_p.set_defaults(func=_cmd_index)

    # --- market (migrated from cmds_market.py) ---

    blk_p = sub.add_parser("blocks", help="板块行情")
    blk_p.add_argument("block_type", type=int)
    blk_p.add_argument("--count", type=int, default=1000)
    blk_p.add_argument("--timeout", type=float, default=None)
    blk_p.add_argument("--json", action="store_true")
    blk_p.set_defaults(func=_cmd_blocks)

    goods_p = sub.add_parser("goods", help="商品行情")
    goods_p.add_argument("symbol")
    goods_p.add_argument("--kind", default="quote", choices=("quote", "bars"))
    goods_p.add_argument("--period", default="day")
    goods_p.add_argument("--count", type=int, default=320)
    goods_p.add_argument("--timeout", type=float, default=None)
    goods_p.add_argument("--json", action="store_true")
    goods_p.set_defaults(func=_cmd_goods)

    f10_p = sub.add_parser("f10", help="F10 资料")
    f10_p.add_argument("symbol")
    f10_p.add_argument("--file", default=None)
    f10_p.add_argument("--timeout", type=float, default=None)
    f10_p.add_argument("--json", action="store_true")
    f10_p.set_defaults(func=_cmd_f10)

    list_p = sub.add_parser("list", help="代码表")
    list_p.add_argument("market", default="0")
    list_p.add_argument("--start", type=int, default=0)
    list_p.add_argument("--count", type=int, default=1000)
    list_p.add_argument("--timeout", type=float, default=None)
    list_p.add_argument("--json", action="store_true")
    list_p.set_defaults(func=_cmd_list)

    uni_p = sub.add_parser("universe", help="标的清单（按类别取全部标的：stock/etf/bond/...）")
    # kind 可选：``--list-class`` / ``--dry-run`` 这两支用法本就不需要先点名类别，
    # 硬要一个位置参数会让"看一眼有哪些类别"变成非得先猜一个类别名。
    uni_p.add_argument(
        "kind",
        nargs="?",
        default="all",
        help="类别：stock / bse / etf / lof / bond / index / bshare / all（默认 all）",
    )
    uni_p.add_argument(
        "--source",
        default="auto",
        help="取数源：auto（依次试 table / sina / tdx）/ table / sina / tdx",
    )
    uni_p.add_argument(
        "--root", default="data", help="本地代码表根（默认 data，即 data/universe.csv）"
    )
    uni_p.add_argument("--limit", type=int, default=None, help="每类最多返回多少条（试水）")
    uni_p.add_argument("--workers", type=int, default=8, help="tdx 探测并发")
    uni_p.add_argument("--show", type=int, default=10, help="终端打印前 N 条（--json 不受影响）")
    uni_p.add_argument("--list-class", action="store_true", help="只列类别表")
    uni_p.add_argument("--dry-run", action="store_true", help="只看各源代价，不真拉全量")
    uni_p.add_argument("--json", action="store_true")
    uni_p.set_defaults(func=_cmd_universe)

    qs_p = sub.add_parser("quotes-snapshot", help="批量快照")
    qs_p.add_argument("symbols", nargs="+")
    qs_p.add_argument("--timeout", type=float, default=None)
    qs_p.add_argument("--json", action="store_true")
    qs_p.set_defaults(func=_cmd_quotes_snapshot)

    return parser
