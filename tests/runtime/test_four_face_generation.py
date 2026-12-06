# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""阶段 4 验收判据：新增一项能力只改「绑定 + 实现」，四面零改动即可调用（A4）。

四个通用入口（CLI ``atst query`` / HTTP ``POST /v13/query/{capability}`` /
WS ``query`` / MCP ``query_capability``）本身已经是 O(1) 的：它们都把任意 capability
字符串交给 ``Client.call``，不逐能力写 ``if``。本判据用一个**动态注册的 demo_echo
能力**证明这一点：

* 只在运行时往 Provider 注册表塞一条 ``CapabilityBinding``（等价于"绑定"那一处改动），
  实现挂在一个测试替身 Client 上（等价于"实现"那一处改动）；
* 四面各自的通用入口立刻能调到它——四面**没有任何一行代码为新能力改动**；
* ``capability_schema`` 也从同一条绑定现读出参数契约，无需第三本手写表。

反向判据：如果存在一条"能力白名单"只覆盖旧能力，demo_echo 就会在某一面被拒，测试即红。
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from atst.providers import CapabilityBinding
from atst.providers.schema import capability_schema
from atst.query import QueryPlanner, QuerySpec
from atst.result import Provenance, QueryResult
from atst.server.mcp._tools_impl import _h_query_capability
from atst.server.runtime_ws import RuntimeJsonRpcHandler

DEMO = "demo_echo"

#: 模拟"绑定"那一处改动：Provider / channel 复用 builtin 的 catalog（无需新 Provider）。
_DEMO_BINDING = CapabilityBinding(
    capability=DEMO,
    provider="builtin",
    channel="catalog",
    backend="web_session",
    method="demo_echo",
    source="builtin",
)


class _EchoClient:
    """替身 Client：把任意 capability 的 args/kwargs 原样回显，记下每次调用。"""

    def __init__(self) -> None:
        plan = QueryPlanner().compile(QuerySpec.build("index_list", provider="builtin"))
        self.result = QueryResult.from_plan(
            [{"echo": True}],
            plan=plan,
            provenance=Provenance.direct(plan),
        )
        self.calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    def __enter__(self) -> _EchoClient:
        return self

    def __exit__(self, *exc: Any) -> None:
        return None

    @staticmethod
    def capabilities() -> tuple[str, ...]:
        return (DEMO,)

    def call(self, capability: str, *args: Any, **kwargs: Any) -> QueryResult[Any]:
        self.calls.append((capability, args, kwargs))
        return self.result


@pytest.fixture
def demo_capability(monkeypatch: pytest.MonkeyPatch) -> None:
    """在运行时完成"绑定 + 实现"两处改动；四面代码一行不碰。"""
    from atst import providers as registry

    # 1. 绑定：把 demo_echo 加进三张派生索引（生产环境这三张表由声明模块 import 期聚合）。
    monkeypatch.setattr(registry, "MIGRATED_BINDINGS", (*registry.MIGRATED_BINDINGS, _DEMO_BINDING))

    table = dict(registry._BINDINGS_BY_KEY)
    table[_DEMO_BINDING.key] = _DEMO_BINDING
    monkeypatch.setattr(registry, "_BINDINGS_BY_KEY", table)

    by_cap = dict(registry._BINDINGS_BY_CAPABILITY)
    by_cap[DEMO] = (_DEMO_BINDING,)
    monkeypatch.setattr(registry, "_BINDINGS_BY_CAPABILITY", by_cap)

    monkeypatch.setattr(
        registry,
        "MIGRATED_CAPABILITIES",
        frozenset({*registry.MIGRATED_CAPABILITIES, DEMO}),
    )

    # 发现面从 Client.capabilities() 现读；让它也看见新能力，schema 才查得到。
    from atst.client.api import Client

    original_capabilities = Client.capabilities
    monkeypatch.setattr(
        Client,
        "capabilities",
        staticmethod(lambda: tuple(sorted((*original_capabilities(), DEMO)))),
    )

    # 2. 实现：WebQuoteSession 上挂一个同名方法（真实项目里这是一个源码方法）。
    from atst.sources.session import WebQuoteSession

    monkeypatch.setattr(
        WebQuoteSession,
        "demo_echo",
        lambda self, value: [{"echo": value}],
        raising=False,
    )


def test_cli_query_reaches_a_brand_new_capability(demo_capability: None) -> None:
    from atst.cli.cmds_kernel import cmd_query

    class Args:
        args_json = '["ping"]'
        kwargs_json = "{}"
        capability = DEMO
        provider = "builtin"
        channel = "catalog"
        currentness = "business"

    # 替身 Client 由 monkeypatch 注入 cmd_query 的构造点。
    echo = _EchoClient()
    from atst.cli import cmds_kernel

    monkeypatch_target = cmds_kernel.Client  # type: ignore[attr-defined]
    original = monkeypatch_target
    cmds_kernel.Client = lambda **_: echo  # type: ignore[assignment,misc]
    try:
        assert cmd_query(Args()) == 0  # type: ignore[arg-type]
    finally:
        cmds_kernel.Client = original  # type: ignore[assignment]
    assert echo.calls[0][0] == DEMO
    assert echo.calls[0][1] == ("ping",)


def test_ws_query_reaches_a_brand_new_capability(demo_capability: None) -> None:
    echo = _EchoClient()
    handler = RuntimeJsonRpcHandler(echo)  # type: ignore[arg-type]
    raw = handler.handle_message(
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "query",
                "params": {
                    "capability": DEMO,
                    "provider": "builtin",
                    "args": ["ping"],
                    "kwargs": {},
                },
            }
        )
    )
    assert raw is not None
    assert "result" in json.loads(raw)
    assert echo.calls[0][0] == DEMO
    assert echo.calls[0][1] == ("ping",)


def test_mcp_query_capability_reaches_a_brand_new_capability(demo_capability: None) -> None:
    echo = _EchoClient()
    payload = _h_query_capability(
        echo,  # type: ignore[arg-type]
        {"capability": DEMO, "provider": "builtin", "args": ["ping"], "kwargs": {}},
    )
    assert "meta" in payload
    assert echo.calls[0][0] == DEMO
    assert echo.calls[0][1] == ("ping",)


def test_http_query_reaches_a_brand_new_capability(demo_capability: None) -> None:
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from atst.server.runtime_http import create_runtime_app

    echo = _EchoClient()
    app = create_runtime_app(echo)  # type: ignore[arg-type]
    with TestClient(app) as test_client:
        response = test_client.post(
            f"/v13/query/{DEMO}",
            json={"provider": "builtin", "args": ["ping"], "kwargs": {}},
        )
    assert response.status_code == 200
    assert echo.calls[-1][0] == DEMO
    assert echo.calls[-1][1] == ("ping",)


def test_schema_is_derived_from_the_same_binding(demo_capability: None) -> None:
    """新增能力的参数契约由同一条绑定现读，不需要第四本手写表。"""
    schema = capability_schema(DEMO, provider="builtin")
    assert schema["capability"] == DEMO
    assert "value" in schema["parameters"]["properties"]


def test_generic_query_paths_contain_no_capability_allowlist() -> None:
    """四面通用入口不许有「能力白名单」：那会让 demo_echo 在某一面被拒。

    判据从 AST 现读：四个**通用 query 分支**的函数体内不得出现任何字符串常量等于
    具体能力名（``capability`` / 路由字段名不算）。WS 的便捷方法分支（quotes/bars/
    snapshot…）是显式保留的别名，不属通用入口，故只扫 ``if method == "query"`` 那一支。
    """
    import ast
    import inspect
    from pathlib import Path

    from atst.cli.cmds_kernel import cmd_query
    from atst.server.mcp._tools_impl import _h_query_capability

    root = Path(__file__).resolve().parents[2]

    def _ws_query_branch(tree: ast.AST) -> list[ast.AST]:
        """只取 WS ``_dispatch`` 里 ``if method == "query":`` 那一支。"""
        out: list[ast.AST] = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.If):
                continue
            test = node.test
            if (
                isinstance(test, ast.Compare)
                and isinstance(test.left, ast.Name)
                and test.left.id == "method"
                and any(
                    isinstance(c, ast.Constant) and c.value == "query" for c in test.comparators
                )
            ):
                out.extend(node.body)
        return out

    handlers: list[tuple[str, list[ast.AST]]] = [
        ("cli.cmd_query", [ast.parse(inspect.getsource(cmd_query))]),
        ("mcp._h_query_capability", [ast.parse(inspect.getsource(_h_query_capability))]),
        (
            "http.query_capability",
            [
                n
                for n in ast.walk(
                    ast.parse((root / "atst/server/runtime_http.py").read_text(encoding="utf-8"))
                )
                if isinstance(n, ast.FunctionDef) and n.name == "query_capability"
            ],
        ),
        (
            "ws._dispatch[query]",
            _ws_query_branch(
                ast.parse((root / "atst/server/runtime_ws.py").read_text(encoding="utf-8"))
            ),
        ),
    ]
    # 这些字符串是协议/路由词，不是能力白名单。
    _ROUTING_LITERALS = frozenset(
        {
            "capability",
            "provider",
            "channel",
            "currentness",
            "args",
            "kwargs",
            "query",
            "business",
            "cli_query",
            "http_body",
            "ws_params",
            "mcp_arguments",
        }
    )
    from atst.client.api import Client

    known = set(Client.capabilities())

    offenders: dict[str, list[str]] = {}
    for name, branches in handlers:
        assert branches, f"{name} 的通用分支没找到（判据空转）"
        for branch in branches:
            for node in ast.walk(branch):
                if (
                    isinstance(node, ast.Constant)
                    and isinstance(node.value, str)
                    and node.value in known
                    and node.value not in _ROUTING_LITERALS
                ):
                    offenders.setdefault(name, []).append(node.value)

    assert offenders == {}, (
        f"通用 query 入口出现了能力名白名单：{offenders}；"
        "新增能力必须只改绑定+实现两处，四面通用入口零改动"
    )
