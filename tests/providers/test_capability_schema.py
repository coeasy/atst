# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""能力参数契约（``atst.providers.schema``）的契约测试。

判据只有三条，全部**现算**、不抄名单：

1. 每一项已迁移能力都能导出 schema（``manual`` 允许为 True，但键必须齐）；
2. 有真实签名的能力，``parameters.required`` 与 ``inspect.signature`` 一致；
3. 核心能力（bars/quotes/…）走 ``Client`` 方法签名，不落第二份手写表。
"""

from __future__ import annotations

import inspect

import pytest

from atst.client.api import Client
from atst.providers.schema import capability_schema, capability_schemas


def test_every_public_capability_has_a_schema() -> None:
    schemas = capability_schemas()
    assert {item["capability"] for item in schemas} == set(Client.capabilities())
    for item in schemas:
        assert set(item) >= {
            "capability",
            "status",
            "provider",
            "channel",
            "backend",
            "summary",
            "parameters",
            "manual",
        }
        if item["manual"]:
            assert item["parameters"] is None
        else:
            assert item["parameters"]["type"] == "object"


def test_limit_pool_schema_matches_the_real_signature() -> None:
    """抽样一条 ``web_session`` 绑定：参数名/默认值/必填必须来自真实签名。"""
    from atst.sources.session import WebQuoteSession

    schema = capability_schema("limit_pool")
    assert schema["backend"] == "web_session"
    assert schema["manual"] is False
    params = schema["parameters"]
    assert set(params["properties"]) == {"pool", "date", "page", "limit"}
    assert params["properties"]["pool"]["default"] == "zt"
    assert params["properties"]["page"]["type"] == "integer"
    assert params["required"] == []
    assert params["positional"] == ["pool"]
    assert params["additionalProperties"] is False

    signature = inspect.signature(WebQuoteSession.limit_pool)
    #: D1/D2 后能力方法改为实例方法，``self`` 是会话注入形参，不进能力契约。
    assert set(signature.parameters) - {"self"} == set(params["properties"])


@pytest.mark.parametrize("capability", ["bars", "quotes", "snapshot", "minute", "trades"])
def test_core_capabilities_use_client_signatures(capability: str) -> None:
    schema = capability_schema(capability)
    assert schema["backend"] == "core"
    assert schema["core"] is True
    assert schema["manual"] is False
    signature = inspect.signature(getattr(Client, capability))
    declared = set(schema["parameters"]["properties"])
    #: 注入形参（provider/channel/self）不进契约，其余签名参数一个不能少。
    expected = {
        name for name in signature.parameters if name not in {"self", "provider", "channel"}
    }
    assert expected <= declared


def test_manual_backends_are_marked_not_invented() -> None:
    """``composed`` 没有单一实现方法：如实标 manual，不编参数。"""
    schema = capability_schema("adjusted_bars")
    assert schema["backend"] == "composed"
    assert schema["manual"] is True
    assert schema["parameters"] is None


def test_unknown_capability_is_rejected() -> None:
    from atst.errors import ValidationError

    with pytest.raises(ValidationError):
        capability_schema("definitely_not_a_capability")
