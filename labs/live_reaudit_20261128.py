"""Fresh comprehensive live re-audit probe for atst (2026-11-28)."""

from __future__ import annotations

import json
import socket
import sys
import time
from pathlib import Path

ROOT = Path("P:/github_public/tstdx")
sys.path.insert(0, str(ROOT))

from atst import Client  # noqa: E402
from atst.client.sync import TdxClient  # noqa: E402
from atst.diagnostics import warning_sink  # noqa: E402
from atst.errors import (  # noqa: E402
    CommandOffline,
    IntegrityViolation,
    ParseError,
    SourceDeprecated,
    TdxError,
    TruncatedDataError,
    ValidationError,
    WebSourceError,
)
from atst.reader.formats import DayBarReader  # noqa: E402
from atst.reader.tdx_config import BoardConfigReader, IndustryConfigReader  # noqa: E402
from atst.transport.hosts import DEFAULT_HOST_POOL  # noqa: E402
from atst.transport.speedtest import probe  # noqa: E402

REPORT: dict = {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "probes": {}}

#: 失败分类表：顺序即优先级（子类在前）。阶段 5 第 5 条要的是"区分代码回归与外部波动"，
#: 所以分类必须落在**处置不同**的边界上，而不是照抄异常类名：``web_source`` 多半是
#: 上游反爬（外部波动），``parse``/``integrity`` 几乎一定是代码或布局回归。
_FAILURE_CLASSES = (
    (SourceDeprecated, "source_deprecated"),
    (CommandOffline, "command_offline"),
    (TruncatedDataError, "truncated"),
    (IntegrityViolation, "integrity"),
    (ParseError, "parse"),
    (ValidationError, "validation"),
    (WebSourceError, "web_source"),
    (TdxError, "tdx_other"),
)


def classify(exc: BaseException) -> str:
    """把异常归到"处置不同"的一类；网络层单列，因为它不是库的判决。"""
    for kind, label in _FAILURE_CLASSES:
        if isinstance(exc, kind):
            return label
    if isinstance(exc, (OSError, socket.timeout, TimeoutError)):
        return "network"
    return "other"


def mask_host(host: str) -> str:
    """脱敏主机标识：保留首末段与端口，中间打星。

    报告会进仓/进 issue，完整 IP 是没必要的暴露面；但"这台主机和那台主机不同"这个
    信息必须留住——否则同一个外部波动在报告里看起来像两个独立的代码缺陷。
    """
    text = str(host)
    address, _, port = text.partition(":")
    parts = address.split(".")
    if len(parts) == 4:
        address = f"{parts[0]}.***.***.{parts[3]}"
    return f"{address}:{port}" if port else address


def brief(value, limit: int = 240):
    text = repr(value)
    return text[:limit] + ("..." if len(text) > limit else "")


def _expect_error(fn, kind: type[BaseException], needle: str) -> str:
    """断言"该失败的地方按**约定的那一类**失败"。

    有些探针问的不是"能取到数吗"，而是"这条契约还在不在"（例如必填参数必须在入口
    拒绝）。这类探针**拿到数据才是红**——把它们写成 ``pytest.raises`` 的形状，
    失败分类才有意义。
    """
    try:
        value = fn()
    except kind as exc:
        text = str(exc)
        if needle not in text:
            raise AssertionError(f"错误类型对但信息里没有 {needle!r}：{text}") from exc
        return f"raised {type(exc).__name__}: {text[:120]}"
    raise AssertionError(f"预期 {kind.__name__}（含 {needle!r}），实际返回 {brief(value, 80)}")


def _warnings_of(result) -> list[dict[str, str]]:
    meta = getattr(result, "meta", None)
    items = getattr(meta, "warnings", ()) or ()
    return [
        {"code": str(getattr(item.code, "value", item.code)), "message": str(item.message)}
        for item in items
    ]


def _meta_of(result) -> dict:
    meta = getattr(result, "meta", None)
    if meta is None:
        return {}
    provenance = getattr(meta, "provenance", None)
    steps = getattr(provenance, "steps", ()) if provenance is not None else ()
    return {
        "provider": getattr(meta, "provider", None),
        "channel": getattr(meta, "channel", None),
        "capability": getattr(meta, "capability", None),
        "fingerprint": getattr(meta, "fingerprint", None),
        "upstream": getattr(provenance, "upstream", None),
        #: 组合能力的每一跳：出问题时能直接看出是"哪条腿"变了，而不用重跑一遍。
        "steps": [
            {
                "capability": getattr(step, "capability", None),
                "provider": getattr(step, "provider", None),
                "channel": getattr(step, "channel", None),
            }
            for step in steps
        ],
        "warnings": _warnings_of(result),
    }


def run(name, fn, *, host: str | None = None):
    """跑一条探针并记录**可定位**的一格。

    阶段 5 第 5 条要求的字段：provider、host 脱敏标识、命令/能力、耗时、重试、
    warnings、失败分类。重试没有全局计数器，因此只记"观测到的重试类告警"条数，
    并显式标注 ``retries_observable``——把"没观测到"写成 0 而不加说明，是让读报告的人
    以为上游一次都没重试。
    """
    started = time.time()
    entry: dict = {"ok": True, "elapsed_ms": 0, "host": mask_host(host) if host else None}
    with warning_sink() as caveats:
        try:
            result = fn()
            entry["result"] = brief(result)
            entry["meta"] = _meta_of(result)
        except Exception as exc:  # record every failure honestly
            entry["ok"] = False
            entry["error"] = f"{type(exc).__name__}: {exc}"
            entry["failure_class"] = classify(exc)
            entry["error_code"] = getattr(exc, "code", None)
            context = getattr(exc, "context", None)
            if isinstance(context, dict):
                entry["error_context"] = {
                    key: brief(value, 120)
                    for key, value in context.items()
                    if key in ("provider", "channel", "capability", "phase", "status", "host")
                }
        entry["elapsed_ms"] = int((time.time() - started) * 1000)
        #: 探针抛异常时结果侧拿不到 warnings，只有 sink 里那一份——两者合并去重。
        sink_items = [
            {"code": str(getattr(item.code, "value", item.code)), "message": str(item.message)}
            for item in caveats
        ]
        known = {
            (item["code"], item["message"]) for item in entry.get("meta", {}).get("warnings", [])
        }
        extra = [item for item in sink_items if (item["code"], item["message"]) not in known]
        if extra:
            entry.setdefault("warnings", []).extend(extra)
        retry_hits = [
            item
            for item in entry.get("warnings", []) + entry.get("meta", {}).get("warnings", [])
            if "retry" in item["code"] or "重试" in item["message"]
        ]
        entry["retries_observed"] = len(retry_hits)
        entry["retries_observable"] = False
    REPORT["probes"][name] = entry
    print(
        f"[{'OK' if entry['ok'] else 'ERR'}] {name}: "
        f"{entry.get('result', entry.get('error'))} ({entry['elapsed_ms']}ms)",
        flush=True,
    )
    return entry


def shape(res):
    data = getattr(res, "data", res)
    if isinstance(data, list):
        head = brief(data[0]) if data else None
        return f"rows={len(data)} meta.provider={getattr(getattr(res, 'meta', None), 'provider', None)} head={head}"
    if isinstance(data, dict):
        return f"keys={list(data)[:8]} meta.provider={getattr(getattr(res, 'meta', None), 'provider', None)}"
    return brief(data)


def _summarise() -> dict:
    """报告首屏：多少条通、多少条失败、失败落在哪一类、哪些能力带告警。

    这一格存在的理由是"区分代码回归与外部波动"：``web_source``/``network`` 变多说明
    今天上游不配合，``parse``/``integrity`` 变多说明布局或代码回归了——两者的处置
    完全不同，混在一个 ``ok=False`` 计数里就没法判断。
    """
    probes = REPORT["probes"]
    failures: dict[str, int] = {}
    providers: dict[str, int] = {}
    warning_codes: dict[str, int] = {}
    for entry in probes.values():
        if not entry["ok"]:
            failures[entry.get("failure_class", "other")] = (
                failures.get(entry.get("failure_class", "other"), 0) + 1
            )
        meta = entry.get("meta") or {}
        if meta.get("provider"):
            providers[meta["provider"]] = providers.get(meta["provider"], 0) + 1
        for item in (meta.get("warnings") or []) + (entry.get("warnings") or []):
            warning_codes[item["code"]] = warning_codes.get(item["code"], 0) + 1
    total = len(probes)
    return {
        "total": total,
        "ok": sum(1 for entry in probes.values() if entry["ok"]),
        "failed": total - sum(1 for entry in probes.values() if entry["ok"]),
        "failure_classes": dict(sorted(failures.items(), key=lambda kv: -kv[1])),
        "providers": dict(sorted(providers.items(), key=lambda kv: -kv[1])),
        "warning_codes": dict(sorted(warning_codes.items(), key=lambda kv: -kv[1])),
    }


def main():
    c = Client()

    run("capabilities.count", lambda: len(Client.capabilities()))

    for symbol in ("sh600519", "sz000001", "hk00700", "usAAPL", "bj833171", "sh880001"):
        run(f"quotes.default.{symbol}", lambda s=symbol: shape(c.quotes(s)))
    run("quotes.explicit.tdx.sh600519", lambda: shape(c.quotes("sh600519", provider="tdx")))
    for provider in ("tencent", "eastmoney", "sina"):
        run(
            f"quotes.explicit.{provider}.sh600519",
            lambda p=provider: shape(c.quotes("sh600519", provider=p)),
        )

    for symbol in ("sh600519", "hk00700", "usAAPL", "bj833171"):
        run(f"bars.day.{symbol}", lambda s=symbol: shape(c.bars(s, period="day", count=5)))
    run("bars.min.sh600519", lambda: shape(c.bars("sh600519", period="1min", count=5)))
    run(
        "bars.qfq.web.tencent",
        lambda: shape(c.bars("sh600519", adjust="qfq", provider="tencent", count=5)),
    )

    run(
        "quotes_batch",
        lambda: brief(
            {
                "items": len(c.quotes_batch(["sh600519", "sz000001", "hk00700", "usAAPL"]).items),
                "statuses": getattr(
                    c.quotes_batch(["sh600519"], provider="tdx"), "status_counts", None
                ),
            }
        ),
    )
    run("snapshot.sh600519", lambda: shape(c.snapshot("sh600519")))
    run("finance.sh600519", lambda: shape(c.finance("sh600519")))
    #: ``f10`` 的 ``filename`` 事实上必填（协议层 GBK 定长字段，空串无法编码）。
    #: 这里钉的是**契约**而不是能力：空 filename 必须在入口给出可读的 ValidationError，
    #: 而不是从 GBK 编码器深处冒一句没有 capability 上下文的错。
    run(
        "f10.blank_filename_rejected",
        lambda: _expect_error(lambda: c.f10("sh600519"), ValidationError, "filename"),
    )
    run("security_count.0", lambda: shape(c.security_count(market=0)))
    run("security_count.1", lambda: shape(c.security_count(market=1)))
    run("minute.sh600519", lambda: shape(c.minute("sh600519")))
    run("trades.sh600519", lambda: shape(c.trades("sh600519")))
    run("capital_changes.sh600519", lambda: shape(c.capital_changes("sh600519")))
    run("adjusted_bars.qfq", lambda: shape(c.adjusted_bars("sh600519", adjust="qfq", count=5)))
    run("adjusted_bars.hfq", lambda: shape(c.adjusted_bars("sh600519", adjust="hfq", count=5)))
    run("call.security_count", lambda: shape(c.call("security_count", market=0)))

    # protocol-level direct client on first reachable host
    reachable = []
    for host in list(DEFAULT_HOST_POOL)[:8]:
        try:
            p = probe(host.host, timeout=2.0)
            if getattr(p, "ok", False):
                reachable.append(host)
        except Exception:
            pass
    REPORT["reachable_hosts"] = [mask_host(h.host) for h in reachable]
    print("reachable hosts:", REPORT["reachable_hosts"], flush=True)
    if reachable:
        chosen = reachable[0]
        tdxc = TdxClient([chosen])
        run("TdxClient.quotes", lambda: brief(tdxc.quotes("sh600519")), host=chosen.host)
        run("TdxClient.bars", lambda: brief(tdxc.bars("sh600519", count=3)), host=chosen.host)
        run("TdxClient.security_count", lambda: brief(tdxc.security_count(0)), host=chosen.host)
        tdxc.close()

    # local official client data
    base = Path("P:/stock/new_tdx64")
    run("local.boards", lambda: len(BoardConfigReader().read(base / "T0002/hq_cache/tdxbk.cfg")))
    run(
        "local.industry",
        lambda: len(IndustryConfigReader().read(base / "T0002/hq_cache/tdxhy.cfg")),
    )
    day = base / "vipdoc/sh/lday/sh600519.day"
    run(
        "local.day.decode",
        lambda: brief(DayBarReader().read(day)[-1] if DayBarReader().read(day) else None),
    )

    out = ROOT / "reports/live_reaudit_2026-11-28.json"
    REPORT["summary"] = _summarise()
    out.write_text(json.dumps(REPORT, ensure_ascii=False, indent=2), encoding="utf-8")
    print("summary:", json.dumps(REPORT["summary"], ensure_ascii=False), flush=True)
    print("wrote", out, flush=True)


if __name__ == "__main__":
    main()
