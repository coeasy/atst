"""WS 面的安全选项与运维边界（P1-11 / 阶段 5 第 1 条）。

方案原文：*"WS：统一 HTTP/WS 的 host/port 配置；增加可选 token 和 TLS，默认关闭；
鉴权失败、TLS 配置错误、慢消费者和多连接隔离均有测试。"*

多连接隔离由 ``test_runtime_ws_handler_isolation.py`` 覆盖，慢消费者由
``test_runtime_ws_streaming.py`` 覆盖；本文件补上剩下的两块，以及"默认关闭"这条
兼容承诺本身：

一 **默认关闭**：``RuntimeWsConfig()`` 不带 token、不带证书——既有部署原样能用。
   这是兼容取舍，任何"顺手把默认值改成开"的改动都必须在这里红。
二 **配置错误当场拒绝**：证书只给一半、token 给空串，都在**构造时**抛 ``ValueError``。
   悄悄退回明文是最坏的失败方式——运维以为开了 TLS，实际在裸奔。
三 **鉴权失败 1008**：握手带错 token / 不带 token 时以 1008 关闭，且**不得到达**
   业务处理器（用 ``StubHandler.calls`` 反证：关了但仍在取数等于没鉴权）。
四 **两种凭据都认**：``Authorization: Bearer <token>`` 与 ``?token=<token>``。
   CLI/浏览器两侧的使用习惯不同，只认一种会让另一侧的接入文档变成谎话。
五 **TLS 真的在跑**：配上证书后 ``wss://`` 通、明文连不上——后者才是"没有悄悄
   退回明文"的行为证据。
六 **CLI 转发**：``--ws-port/--ws-token/--ws-tls-*`` 必须真的落到 ``RuntimeWsConfig``，
   否则参数只是被 argparse 吃掉。

全部走 127.0.0.1 上的临时端口，每个 await 都有墙钟上界。
"""

from __future__ import annotations

import asyncio
import json
import shutil
import socket
import ssl
import subprocess
from pathlib import Path
from typing import Any

import pytest
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidMessage, InvalidStatus

from atst.server.runtime_ws_server import (
    RuntimeWsConfig,
    _is_authorized,
    serve_runtime_ws,
)

BOUND = 5.0
TOKEN = "s3cr3t-token"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class StubHandler:
    """替身：只记账"有没有真的被叫到"，并原样回一帧。"""

    def __init__(self) -> None:
        self.calls = 0

    def handle_message(self, raw: str | bytes) -> str | None:
        self.calls += 1
        message = json.loads(raw)
        if message.get("id") is None:
            return None
        return json.dumps(
            {"jsonrpc": "2.0", "id": message.get("id"), "result": {"stub": message.get("method")}}
        )

    def close(self) -> None:
        return None


async def _serve(port: int, **kwargs: Any) -> tuple[Any, StubHandler]:
    stub = StubHandler()
    server = await serve_runtime_ws(handler=stub, config=RuntimeWsConfig(port=port, **kwargs))
    return server, stub


async def _shutdown(server: Any) -> None:
    server.close()
    await server.wait_closed()


async def _expect_1008(url: str, *, headers: dict[str, str] | None = None) -> Any:
    """连上去、发一帧，期望以 1008 收场；返回关闭码。"""
    code: Any = None
    with pytest.raises(ConnectionClosed) as info:
        async with connect(url, additional_headers=headers or None) as websocket:
            await websocket.send('{"jsonrpc":"2.0","id":1,"method":"quotes"}')
            await asyncio.wait_for(websocket.recv(), timeout=BOUND)
    code = info.value.rcvd.code if info.value.rcvd is not None else None
    return code


# --------------------------------------------------------------------------- 一
def test_the_default_config_keeps_auth_and_tls_off() -> None:
    """默认关闭是兼容承诺：不带 token、不带证书，``tls_enabled`` 为假。"""
    cfg = RuntimeWsConfig()
    assert cfg.token is None
    assert cfg.ssl_certfile is None and cfg.ssl_keyfile is None
    assert cfg.tls_enabled is False
    assert (cfg.host, cfg.port, cfg.path) == ("127.0.0.1", 8765, "/v13/ws")


# --------------------------------------------------------------------------- 二
@pytest.mark.parametrize(
    ("cert", "key"),
    [("cert.pem", None), (None, "key.pem")],
    ids=["only-cert", "only-key"],
)
def test_half_configured_tls_is_rejected_at_construction(cert: str | None, key: str | None) -> None:
    """证书只给一半 → 构造即 ``ValueError``，不许悄悄退回明文。"""
    with pytest.raises(ValueError, match="同时提供"):
        RuntimeWsConfig(ssl_certfile=cert, ssl_keyfile=key)


@pytest.mark.parametrize("blank", ["", "   ", "\t\n"])
def test_a_blank_token_is_rejected_at_construction(blank: str) -> None:
    """空串 token 会被 ``_is_authorized`` 当成"要鉴权但永不通过"，等价于拒绝所有连接。

    这种"看着开了鉴权、实际谁连不上"的配置错误必须在构造时暴露，而不是等运维去
    翻日志找为什么全是 1008。
    """
    with pytest.raises(ValueError, match="不能是空串"):
        RuntimeWsConfig(token=blank)


@pytest.mark.asyncio
async def test_tls_files_are_actually_loaded_not_ignored() -> None:
    """配了证书路径就要真去加载：路径不存在必须抛，不能当没配。

    这是"没有悄悄退回明文"的结构证据——若实现把 ``ssl=`` 丢掉，这条会以
    "服务器正常启动"收场，判据就红了。
    """
    port = _free_port()
    with pytest.raises((FileNotFoundError, ssl.SSLError, OSError)):
        await serve_runtime_ws(
            handler=StubHandler(),
            config=RuntimeWsConfig(
                port=port,
                ssl_certfile=str(Path(__file__).with_name("no-such-cert.pem")),
                ssl_keyfile=str(Path(__file__).with_name("no-such-key.pem")),
            ),
        )


# --------------------------------------------------------------------------- 三
@pytest.mark.asyncio
async def test_a_missing_credential_closes_with_1008_and_never_reaches_the_handler() -> None:
    """配了 token 却不带凭据 → 1008，且处理器一次都没被叫到。"""
    port = _free_port()
    server, stub = await _serve(port, token=TOKEN)
    try:
        code = await asyncio.wait_for(_expect_1008(f"ws://127.0.0.1:{port}/v13/ws"), BOUND)
    finally:
        await _shutdown(server)
    assert code == 1008, f"未鉴权连接的关闭码是 {code}，不是 1008"
    assert stub.calls == 0, "鉴权失败了却仍然把请求送进了业务处理器"


@pytest.mark.asyncio
async def test_a_wrong_token_closes_with_1008() -> None:
    port = _free_port()
    server, stub = await _serve(port, token=TOKEN)
    try:
        code = await asyncio.wait_for(
            _expect_1008(
                f"ws://127.0.0.1:{port}/v13/ws",
                headers={"Authorization": "Bearer not-the-token"},
            ),
            BOUND,
        )
    finally:
        await _shutdown(server)
    assert code == 1008
    assert stub.calls == 0


# --------------------------------------------------------------------------- 四
@pytest.mark.asyncio
async def test_a_bearer_header_is_accepted() -> None:
    """``Authorization: Bearer <token>`` 是服务端/脚本侧的常规写法。"""
    port = _free_port()
    server, stub = await _serve(port, token=TOKEN)
    try:
        async with connect(
            f"ws://127.0.0.1:{port}/v13/ws",
            additional_headers={"Authorization": f"Bearer {TOKEN}"},
        ) as websocket:
            await websocket.send('{"jsonrpc":"2.0","id":11,"method":"bars"}')
            raw = str(await asyncio.wait_for(websocket.recv(), timeout=BOUND))
    finally:
        await _shutdown(server)
    assert json.loads(raw)["id"] == 11
    assert stub.calls == 1


@pytest.mark.asyncio
async def test_a_token_query_parameter_is_accepted() -> None:
    """``?token=`` 是浏览器 WebSocket 唯一能带凭据的方式（无法自定义请求头）。"""
    port = _free_port()
    server, stub = await _serve(port, token=TOKEN)
    try:
        async with connect(f"ws://127.0.0.1:{port}/v13/ws?token={TOKEN}") as websocket:
            await websocket.send('{"jsonrpc":"2.0","id":12,"method":"quotes"}')
            raw = str(await asyncio.wait_for(websocket.recv(), timeout=BOUND))
    finally:
        await _shutdown(server)
    assert json.loads(raw)["id"] == 12
    assert stub.calls == 1


@pytest.mark.asyncio
async def test_an_open_server_needs_no_credential() -> None:
    """没配 token 时凭据不是必需的——否则"默认关闭"就成了一句空话。"""
    port = _free_port()
    server, stub = await _serve(port)
    try:
        async with connect(f"ws://127.0.0.1:{port}/v13/ws") as websocket:
            await websocket.send('{"jsonrpc":"2.0","id":13,"method":"quotes"}')
            raw = str(await asyncio.wait_for(websocket.recv(), timeout=BOUND))
    finally:
        await _shutdown(server)
    assert json.loads(raw)["id"] == 13


# --------------------------------------------------------------------------- 四(补)
@pytest.mark.parametrize(
    ("path", "headers", "expected"),
    [
        ("/v13/ws", {"authorization": "Bearer t"}, True),
        ("/v13/ws", {"authorization": "Bearer t2"}, False),
        ("/v13/ws", {"authorization": "t"}, False),
        ("/v13/ws", {}, False),
        ("/v13/ws?token=t", {}, True),
        ("/v13/ws?a=1&token=t", {}, True),
        ("/v13/ws?token=t2", {}, False),
        ("/v13/ws?token=", {}, False),
        ("/v13/ws?token=t&token=u", {}, True),
    ],
)
def test_the_authorization_predicate_is_exact(
    path: str, headers: dict[str, str], expected: bool
) -> None:
    """凭据判定必须是精确匹配：前缀、空值、多值都不许糊过去。"""
    assert _is_authorized(path, headers, "t") is expected


# --------------------------------------------------------------------------- 五
def _openssl_available() -> bool:
    return shutil.which("openssl") is not None


@pytest.fixture(scope="module")
def tls_pair(tmp_path_factory: pytest.TempPathFactory) -> tuple[str, str]:
    """现生成一张自签证书（不把私钥进仓）；无 openssl 则跳过。"""
    if not _openssl_available():  # pragma: no cover —— 环境相关
        pytest.skip("需要 openssl 生成临时自签证书")
    directory = tmp_path_factory.mktemp("tls")
    cert = directory / "cert.pem"
    key = directory / "key.pem"
    subprocess.run(  # noqa: S603 —— 固定参数，无用户输入
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-keyout",
            str(key),
            "-out",
            str(cert),
            "-days",
            "1",
            "-nodes",
            "-subj",
            "/CN=127.0.0.1",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
        ],
        check=True,
        capture_output=True,
    )
    return str(cert), str(key)


def _insecure_client_context() -> ssl.SSLContext:
    """自签证书链的信任问题不属于本判据的射程，只验"确实走了 TLS"。"""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


@pytest.mark.asyncio
async def test_tls_serves_wss_and_refuses_plaintext(tls_pair: tuple[str, str]) -> None:
    """配上证书后：``wss://`` 能通，明文 ``ws://`` 连不上。

    后半句才是重点——它证明 ``ssl=`` 真的传给了 server，而不是"TLS 参数被接受、
    监听仍是明文"（这种半吊子实现下 ``wss://`` 客户端会在握手阶段失败，而
    ``ws://`` 客户端照样连得上，两条断言正好一正一反把它夹住）。
    """
    cert, key = tls_pair
    port = _free_port()
    server, stub = await _serve(port, ssl_certfile=cert, ssl_keyfile=key)
    try:
        async with connect(
            f"wss://127.0.0.1:{port}/v13/ws", ssl=_insecure_client_context()
        ) as websocket:
            await websocket.send('{"jsonrpc":"2.0","id":21,"method":"bars"}')
            raw = str(await asyncio.wait_for(websocket.recv(), timeout=BOUND))
        assert json.loads(raw)["id"] == 21
        assert stub.calls == 1

        # 明文客户端撞 TLS 监听：握手读不到 HTTP 状态行（EOF / InvalidMessage /
        # InvalidStatus 视实现与版本而定，三者都表示"这条连接根本没成为 WS 会话"）。
        with pytest.raises(
            (InvalidMessage, InvalidStatus, ConnectionClosed, EOFError, OSError, ssl.SSLError)
        ):
            async with connect(f"ws://127.0.0.1:{port}/v13/ws") as plain:
                await asyncio.wait_for(plain.recv(), timeout=BOUND)
    finally:
        await _shutdown(server)


@pytest.mark.asyncio
async def test_tls_and_token_compose(tls_pair: tuple[str, str]) -> None:
    """两个选项同时开：先 TLS 后鉴权，顺序错了任何一条都不通。"""
    cert, key = tls_pair
    port = _free_port()
    server, stub = await _serve(port, token=TOKEN, ssl_certfile=cert, ssl_keyfile=key)
    try:
        with pytest.raises(ConnectionClosed) as info:
            async with connect(
                f"wss://127.0.0.1:{port}/v13/ws", ssl=_insecure_client_context()
            ) as websocket:
                await websocket.send('{"jsonrpc":"2.0","id":22,"method":"quotes"}')
                await asyncio.wait_for(websocket.recv(), timeout=BOUND)
        code = info.value.rcvd.code if info.value.rcvd is not None else None
        assert code == 1008
        assert stub.calls == 0

        async with connect(
            f"wss://127.0.0.1:{port}/v13/ws",
            ssl=_insecure_client_context(),
            additional_headers={"Authorization": f"Bearer {TOKEN}"},
        ) as websocket:
            await websocket.send('{"jsonrpc":"2.0","id":23,"method":"quotes"}')
            raw = str(await asyncio.wait_for(websocket.recv(), timeout=BOUND))
        assert json.loads(raw)["id"] == 23
    finally:
        await _shutdown(server)


# --------------------------------------------------------------------------- 六
def test_the_cli_forwards_ws_options_into_the_config(monkeypatch: pytest.MonkeyPatch) -> None:
    """``atst serve --ws ...`` 的四个新开关必须原样落到 ``_serve_http_and_ws``。

    不转发的话参数只是被 argparse 吃掉：运维以为开了鉴权，实际服务面是敞开的。
    """
    from types import SimpleNamespace

    from atst.cli import cmds_hosts

    captured: dict[str, Any] = {}

    def _fake(**kwargs: Any) -> int:
        captured.update(kwargs)
        return 0

    monkeypatch.setattr(cmds_hosts, "_serve_http_and_ws", _fake)
    args = SimpleNamespace(
        bind="127.0.0.1",
        port=8000,
        ws=True,
        ws_port=9911,
        ws_token=TOKEN,
        ws_tls_cert="/tmp/c.pem",
        ws_tls_key="/tmp/k.pem",
    )
    assert cmds_hosts._cmd_serve(args) == 0
    assert captured == {
        "host": "127.0.0.1",
        "port": 8000,
        "ws_port": 9911,
        "ws_token": TOKEN,
        "ws_tls_cert": "/tmp/c.pem",
        "ws_tls_key": "/tmp/k.pem",
    }


def test_the_cli_flags_exist_with_off_by_default_values() -> None:
    """argparse 层：三个安全开关缺省为空（默认关闭），``--ws-port`` 缺省 8765。"""
    from atst.cli.parser import build_parser

    args = build_parser().parse_args(["serve", "--ws"])
    assert args.ws_port == 8765
    assert args.ws_token is None
    assert args.ws_tls_cert is None
    assert args.ws_tls_key is None
