# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""阶段 5 第 2 条：四个服务面的**实链**冒烟——真 ``Client``，不是 FakeClient。

方案原文：*"CLI/HTTP/WS/MCP 各选择 quotes、bars 和一项组合/批量能力，使用真实 Client
进入 live 套件；FakeClient 继续用于确定性协议翻译测试。"*

为什么要单独一文件：四个面各自的确定性判据（``test_migrated_surfaces_v13.py`` 等）
全部用 FakeClient 喂固定返回值——它们证明的是"字段翻译对不对"，**证明不了**"这条
面能不能把一个真请求走完"。两者之间隔着一整层真实世界：序列化、Provider 绑定、
``ResultMeta`` 的现算字段、以及各面自己的入参收口。第 26 轮之前的 WS 面就是这样
在没有任何一次真连接的情况下"全绿"的。

判据口径与 ``test_tdx_core_chain.py`` 一致：
* **不 skip 连不上**——主站全体下线时这些判据必须红（skip 会让它们变成安慰剂）；
* 只用大盘流动性最好的标的，取不到数只可能是链路问题；
* 每格都断言 ``meta.provider`` 是真实 Provider 名，防止"被空数据糊过去"；
* 组合能力用 ``snapshot``（quotes + 当日 bars 合成），批量能力用双标的 ``quotes``。

四个面全部在**本进程内**驱动：CLI 走 ``atst.cli.main``，HTTP 走 ASGI 直连，WS 走
127.0.0.1 临时端口上的真握手，MCP 走 ``handle_request``（与 stdio 面同一个分派器）。
"""

from __future__ import annotations

import asyncio
import json
import socket
from typing import Any

import pytest

from atst import Client
from atst.server.runtime_ws import RuntimeJsonRpcHandler
from atst.server.runtime_ws_server import RuntimeWsConfig, serve_runtime_ws

pytestmark = pytest.mark.network

PROBE_SYMBOLS: tuple[str, ...] = ("sh600519", "sz000001")

#: 每个 await 的墙钟上界：live 判据宁可超时红，也不许把流水线挂死。
BOUND = 30.0

#: 真实 Provider 名（跨源回退时 ``meta.provider`` 会是候选里的某一个）。
REAL_PROVIDERS = frozenset({"tdx", "eastmoney", "sina", "tencent", "local_vipdoc", "derived"})


@pytest.fixture(scope="module")
def live_client() -> Any:
    """一个真连接的客户端：模块内共享握手，失败直接抛给判据（不兜底、不换源）。"""
    with Client() as client:
        yield client


def _rows(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, dict):
        return [data]
    return list(data)


def _assert_real(payload: dict[str, Any], capability: str) -> dict[str, Any]:
    """wire 载荷的公共断言：出处是真实 Provider，且没有把失败伪装成空数据。"""
    meta = payload.get("meta") or {}
    assert meta.get("provider") in REAL_PROVIDERS, (
        f"{capability} 的 provider 是 {meta.get('provider')!r}，不是真实 Provider"
    )
    assert meta.get("capability") == capability, (
        f"{capability} 的 meta.capability 是 {meta.get('capability')!r}"
    )
    assert "data" in payload, f"{capability} 的 wire 载荷没有 data 键"
    return meta


def _check_quotes(payload: dict[str, Any], face: str) -> None:
    _assert_real(payload, "quotes")
    rows = _rows(payload["data"])
    assert len(rows) == len(PROBE_SYMBOLS), f"[{face}] 两只标的只回了 {len(rows)} 行"
    for row in rows:
        assert row.get("price"), f"[{face}] {row.get('code')} 无价：{row}"
        assert row["high"] >= row["low"] > 0, f"[{face}] {row.get('code')} 高低不成立：{row}"


def _check_bars(payload: dict[str, Any], face: str) -> None:
    _assert_real(payload, "bars")
    rows = _rows(payload["data"])
    assert len(rows) >= 3, f"[{face}] 日线只回了 {len(rows)} 根"
    for row in rows:
        assert 0 < row["low"] <= row["high"], f"[{face}] 高低次序反了：{row}"
        assert row["close"] > 0, f"[{face}] 收盘价不成立：{row}"


def _check_snapshot(payload: dict[str, Any], face: str) -> None:
    """组合能力：``quotes`` + 当日 ``bars(count=1)`` 两半都得给数。"""
    _assert_real(payload, "snapshot")
    snapshot = payload["data"]
    assert isinstance(snapshot, dict), f"[{face}] 快照不是字典：{type(snapshot)}"
    quote = snapshot.get("quote")
    assert isinstance(quote, dict) and quote.get("price"), f"[{face}] 快照缺行情那一半：{snapshot}"
    bar = snapshot.get("prev_close")
    assert isinstance(bar, dict) and bar.get("close"), f"[{face}] 快照缺 K 线那一半：{snapshot}"


# --------------------------------------------------------------------------- CLI
def test_the_cli_face_serves_quotes_bars_and_a_composed_capability(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """CLI：``quotes`` / ``bars`` / ``snapshot`` 三条命令的退出码与产出。

    CLI 是运维手上唯一"不写代码就能验"的面，它红掉时用户的第一反应是"库坏了"。
    这里只断言退出码 0 与输出里出现标的——表格列宽属于渲染细节，不是链路判据。
    """
    from atst.cli import main

    assert main(["quotes", *PROBE_SYMBOLS, "--provider", "tdx"]) == 0
    out = capsys.readouterr().out
    # CLI 的 wire 载荷里 ``code`` 不带市场前缀（``600519``），与 HTTP/WS 同口径。
    for symbol in PROBE_SYMBOLS:
        assert symbol[2:] in out, f"CLI quotes 输出里没有 {symbol}：{out[:400]}"

    assert main(["bars", PROBE_SYMBOLS[0], "--count", "5", "--provider", "tdx"]) == 0
    out = capsys.readouterr().out
    assert out.strip(), "CLI bars 没有任何输出"

    assert main(["snapshot", PROBE_SYMBOLS[0], "--provider", "tdx"]) == 0
    out = capsys.readouterr().out
    assert out.strip(), "CLI snapshot 没有任何输出"


# --------------------------------------------------------------------------- HTTP
def test_the_http_face_serves_quotes_bars_and_a_composed_capability(live_client: Client) -> None:
    """HTTP：同一个 ``Client`` 交给 ASGI 工厂，三条路由各走一遍真请求。"""
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from atst.server.runtime_http import create_runtime_app

    with TestClient(create_runtime_app(live_client)) as http:
        response = http.get(
            "/v13/quotes", params={"symbols": ",".join(PROBE_SYMBOLS), "provider": "tdx"}
        )
        assert response.status_code == 200, response.text
        _check_quotes(response.json(), "http")

        response = http.get(f"/v13/bars/{PROBE_SYMBOLS[0]}", params={"count": 5, "provider": "tdx"})
        assert response.status_code == 200, response.text
        _check_bars(response.json(), "http")

        response = http.get(f"/v13/snapshot/{PROBE_SYMBOLS[0]}", params={"provider": "tdx"})
        assert response.status_code == 200, response.text
        _check_snapshot(response.json(), "http")


# --------------------------------------------------------------------------- WS
def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


async def _ws_round_trip(port: int, payload: dict[str, Any]) -> dict[str, Any]:
    from websockets.asyncio.client import connect

    async with connect(f"ws://127.0.0.1:{port}/v13/ws") as websocket:
        await websocket.send(json.dumps(payload))
        return json.loads(str(await asyncio.wait_for(websocket.recv(), timeout=BOUND)))


def test_the_ws_face_serves_quotes_bars_and_a_composed_capability(live_client: Client) -> None:
    """WS：真握手 + 三帧真请求。

    这一格是"WS 面从没被真连过"这件事的补丁：确定性判据用替身 handler 证明传输层，
    这里证明**真 handler + 真 Client** 能把一个请求走完并回到 wire 形状。
    """

    async def _run() -> list[dict[str, Any]]:
        port = _free_port()
        server = await serve_runtime_ws(
            handler=RuntimeJsonRpcHandler(client=live_client),
            config=RuntimeWsConfig(port=port),
        )
        try:
            replies = []
            for rid, method, params in (
                (1, "quotes", {"symbols": list(PROBE_SYMBOLS), "provider": "tdx"}),
                (2, "bars", {"symbol": PROBE_SYMBOLS[0], "count": 5, "provider": "tdx"}),
                (3, "snapshot", {"symbol": PROBE_SYMBOLS[0], "provider": "tdx"}),
            ):
                reply = await _ws_round_trip(
                    port, {"jsonrpc": "2.0", "id": rid, "method": method, "params": params}
                )
                assert reply.get("id") == rid, f"WS 应答 id 错位：{reply}"
                assert "error" not in reply, f"WS {method} 回了错误：{reply['error']}"
                replies.append(reply["result"])
            return replies
        finally:
            server.close()
            await server.wait_closed()

    quotes, bars, snapshot = asyncio.run(_run())
    _check_quotes(quotes, "ws")
    _check_bars(bars, "ws")
    _check_snapshot(snapshot, "ws")


# --------------------------------------------------------------------------- MCP
def _mcp_call(server: Any, rid: int, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    response = server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": rid,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
    )
    assert response is not None and "error" not in response, f"MCP {name} 回了错误：{response}"
    result = response["result"]
    assert result.get("isError") is False, f"MCP {name} 把业务失败包装成了 isError：{result}"
    return json.loads(result["content"][0]["text"])


def test_the_mcp_face_serves_quotes_bars_and_a_composed_capability(live_client: Client) -> None:
    """MCP：三个工具各调一次，结果正文必须是可以直接 ``json.loads`` 的 wire 载荷。

    走 ``handle_request`` 而不是 stdio：分派器是同一个，stdio 那一层已由
    ``test_mcp_canonical_stdio.py`` 用假 stdin 覆盖，重复驱动只会多一份脆弱。
    """
    from atst.server.mcp import MCPServer

    server = MCPServer(client=live_client)
    try:
        _check_quotes(
            _mcp_call(server, 1, "get_quotes", {"symbols": list(PROBE_SYMBOLS), "provider": "tdx"}),
            "mcp",
        )
        _check_bars(
            _mcp_call(
                server, 2, "get_bars", {"symbol": PROBE_SYMBOLS[0], "count": 5, "provider": "tdx"}
            ),
            "mcp",
        )
        _check_snapshot(
            _mcp_call(server, 3, "get_snapshot", {"symbol": PROBE_SYMBOLS[0], "provider": "tdx"}),
            "mcp",
        )
    finally:
        # 注入的 client 归调用方：``stop()`` 不得关它（同 ``test_injected_mcp_client_is_not_closed_by_server``）。
        server.stop()
