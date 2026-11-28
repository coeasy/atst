# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""Thin WebSocket transport for the canonical v13 JSON-RPC handler.

This module owns transport lifecycle only. It contains no market-data business
logic: every request is delegated to :class:`RuntimeJsonRpcHandler`.
"""

from __future__ import annotations

import asyncio
import contextlib
import copy
import threading
import urllib.parse
from dataclasses import dataclass
from typing import Any

from .runtime_ws import RuntimeJsonRpcHandler

__all__ = ["RuntimeWsConfig", "serve_runtime_ws"]

#: 真实基类，先存一份：``RuntimeJsonRpcHandler`` 这个名字在传输判据里会被替换成替身，
#: 直接拿它做 ``isinstance`` 会在 monkeypatch 生效时抛 TypeError。
_BASE_HANDLER = RuntimeJsonRpcHandler

#: ``copy.copy`` 只复制引用，因此克隆自定义子类时必须把"属于单条连接"的可变状态
#: 全换成新对象，否则两条连接仍共享 ``_send``（A 的推送打到 B 的 socket）和订阅表。
_PER_CONNECTION_STATE: tuple[tuple[str, Any], ...] = (
    ("_loop", lambda: None),
    ("_send", lambda: None),
    ("_async_client", lambda: None),
    ("_subs", dict),
    ("_seq", lambda: 0),
    ("_subs_lock", threading.RLock),
    ("_pending_pushes", list),
    ("_sub_providers", dict),
    ("_sub_symbols", dict),
)


def _clone_for_connection(rpc: Any) -> Any:
    """造一份连接私有的 handler；无法安全克隆的鸭子类型 handler 按历史行为共享。"""
    # 1) 内置 handler：新实例、共享调用方的 client（所有权仍归调用方 / 宿主）。
    if type(rpc) is _BASE_HANDLER:
        return RuntimeJsonRpcHandler(client=rpc.client)
    # 2) 自定义类且构造签名兼容 ``client=``：让它自己的 __init__ 建全新连接态。
    client = getattr(rpc, "client", None)
    if client is not None:
        try:
            return type(rpc)(client=client)
        except (TypeError, AttributeError):
            pass
    # 3) 内置类的子类（构造要额外参数）：浅拷贝 + 逐项换掉已知的连接私有状态。
    if isinstance(rpc, _BASE_HANDLER):
        clone = copy.copy(rpc)
        for name, factory in _PER_CONNECTION_STATE:
            if hasattr(clone, name):
                setattr(clone, name, factory())
        return clone
    # 4) 完全任意的鸭子类型 handler（只承诺 handle_message 等接口）：我们不知道它
    #    哪些字段是连接私有的，浅拷贝或改字段都可能把它的业务状态一起拆散。此处
    #    按历史行为共享原实例——**约定此类 handler 自己不得把 _send 等连接态跨连接
    #    复用**；有连接态的自定义处理器应继承 RuntimeJsonRpcHandler（走 2/3）。
    return rpc


@dataclass(frozen=True, slots=True)
class RuntimeWsConfig:
    host: str = "127.0.0.1"
    port: int = 8765
    path: str = "/v13/ws"
    max_size: int = 1_048_576
    #: 可选鉴权（默认关闭，保持既有部署兼容）：非空时要求握手带
    #: ``Authorization: Bearer <token>`` 或查询串 ``?token=<token>``。
    token: str | None = None
    #: 可选 TLS（默认关闭）：证书与私钥**同时**给出才启用 ``wss://``；
    #: 只给一个视为配置错误，当场拒绝而不是悄悄退回明文。
    ssl_certfile: str | None = None
    ssl_keyfile: str | None = None

    def __post_init__(self) -> None:
        if bool(self.ssl_certfile) != bool(self.ssl_keyfile):
            raise ValueError("WebSocket TLS 需要证书与私钥同时提供（ssl_certfile / ssl_keyfile）")
        if self.token is not None and not str(self.token).strip():
            raise ValueError("WebSocket token 不能是空串；不需要鉴权请保持 None")

    @property
    def tls_enabled(self) -> bool:
        return bool(self.ssl_certfile and self.ssl_keyfile)


def _request_parts(websocket: Any) -> tuple[str, dict[str, str]]:
    """取握手的路径与请求头（``websockets`` 新老 API 都容忍）。"""
    request = getattr(websocket, "request", None)
    raw_path = str(getattr(request, "path", "") or "")
    headers_obj = getattr(request, "headers", None)
    headers: dict[str, str] = {}
    if headers_obj is not None:
        with contextlib.suppress(Exception):
            headers = {str(k).lower(): str(v) for k, v in headers_obj.items()}
    return raw_path, headers


def _is_authorized(raw_path: str, headers: dict[str, str], token: str) -> bool:
    if headers.get("authorization", "") == f"Bearer {token}":
        return True
    query = urllib.parse.urlparse(raw_path).query
    values = urllib.parse.parse_qs(query).get("token", [])
    return bool(values) and values[0] == token


async def serve_runtime_ws(
    *,
    handler: RuntimeJsonRpcHandler | None = None,
    config: RuntimeWsConfig | None = None,
) -> Any:
    """Start the v13 WebSocket server and return the websockets server object.

    生命周期：传入 ``handler`` 时它归调用方，本函数不动它。不传时这里造一份，并把它
    登记在返回的 server 上（``server.atst_handler``）——宿主停机时记得
    :meth:`RuntimeJsonRpcHandler.close`，那是这条所有权链唯一的落点（``__main__``
    宿主就是这么收尾的）。它释放的是自造内核的收尾责任，不是连接池：每次 JSON-RPC
    取数用的是即用即关的家族客户端，进程里没有跨调用留下的池。

    安全选项默认关闭（``token=None`` / 无证书），保持既有部署兼容；一旦配置，
    鉴权失败在握手阶段就以 1008 关闭，TLS 由 ``websockets`` 的 ``ssl=`` 承担。
    """

    try:
        from websockets.asyncio.server import serve
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("WebSocket 服务需要安装可选依赖: pip install atst[server]") from exc

    owns_handler = handler is None
    rpc = handler or RuntimeJsonRpcHandler()
    cfg = config or RuntimeWsConfig()
    canonical_path = cfg.path if cfg.path.startswith("/") else f"/{cfg.path}"
    ssl_context = None
    if cfg.tls_enabled:
        import ssl

        ssl_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ssl_context.load_cert_chain(cfg.ssl_certfile, cfg.ssl_keyfile)  # type: ignore[arg-type]

    async def _connection(websocket: Any) -> None:
        raw_path, headers = _request_parts(websocket)
        request_path = urllib.parse.urlparse(raw_path).path or raw_path
        if request_path is not None and request_path != canonical_path:
            await websocket.close(code=1008, reason="unsupported path")
            return
        if cfg.token is not None and not _is_authorized(raw_path, headers, cfg.token):
            await websocket.close(code=1008, reason="unauthorized")
            return
        # 每条连接一份 handler：流式订阅表是连接私有的，不能让两条连接串台。
        # P0-6：传入 handler 的场景同样 per-connection 克隆（共享同一个 Client）——
        # 过去共用同一实例时 bind_connection 互相覆盖 _send，A 连接的推送会打到
        # B 的 socket。``server.atst_handler`` 的所有权口径不变（仍指向调用方那份）。
        conn_handler = _clone_for_connection(rpc)
        # 替身 handler（传输判据用）未必有流式控制面，按能力绑定，避免 AttributeError。
        binder = getattr(conn_handler, "bind_connection", None)
        if binder is not None:
            # 连接处理器需要"这条连接正在跑的事件循环"，才能把推送帧调度到正确的 socket。
            # 用 ``get_running_loop`` 而非 ``get_event_loop``：后者在 3.12 已弃用且可能
            # 造出一个不属于本连接的循环，导致 ``run_coroutine_threadsafe`` 调度错循环、
            # 推送帧石沉大海（第 31 轮 WS 流式判据踩到的坑）。
            binder(asyncio.get_running_loop(), websocket.send)
        try:
            async for raw in websocket:
                # handle_message 是**同步**的：里面是真实 socket 取数 + 结果 json.dumps。
                # 直接在事件循环里调用会拿住整条循环——一个慢请求拖死所有其他连接。
                # HTTP 面不吃这个亏是因为它的路由是同步 def，FastAPI 自动丢线程池；
                # 这里同一口径由 to_thread 补齐（第 26 轮）。逐条 await，
                # 因此同一连接上的应答顺序不变。
                response = await asyncio.to_thread(conn_handler.handle_message, raw)
                if response is not None:
                    # 客户端可能在服务器回帧前就关闭：send 的竞态失败吞掉，不拖垮连接。
                    with contextlib.suppress(Exception):
                        await websocket.send(response)
        finally:
            # 连接断开：停掉本连接拥有的全部实时流，避免 worker 线程/任务泄漏。
            stopper = getattr(conn_handler, "stop_all_subscriptions", None)
            if stopper is not None:
                with contextlib.suppress(Exception):
                    await stopper()

    server = await serve(
        _connection,
        cfg.host,
        cfg.port,
        max_size=cfg.max_size,
        ssl=ssl_context,
    )
    if owns_handler:
        server.atst_handler = rpc
    return server


if __name__ == "__main__":  # pragma: no cover
    import asyncio
    import contextlib

    _CFG = RuntimeWsConfig()

    async def _serve_forever() -> None:
        server = await serve_runtime_ws(config=_CFG)
        print(
            f"atst v13 WebSocket JSON-RPC 已监听 ws://{_CFG.host}:{_CFG.port}{_CFG.path}",
            flush=True,
        )
        try:
            async with server:
                await server.serve_forever()
        finally:
            owned = getattr(server, "atst_handler", None)
            if owned is not None:
                # P1-9/M4：close() 已是协程——同一 loop 内直接 await，残留流真的被
                # 排空，而不是旧同步实现里 run_coroutine_threadsafe 白等 5 秒后超时。
                closed = owned.close()
                if asyncio.iscoroutine(closed):
                    with contextlib.suppress(Exception):
                        await closed

    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(_serve_forever())
