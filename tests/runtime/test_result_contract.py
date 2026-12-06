# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""复审 A3/D4：返回形状与空结果语义由**声明**决定，不是执行器里的能力名单。

执行器过去写死 ``if cap == "bars" ...`` / ``_DICT_ROW_CAPABILITIES``。这两件事都是
能力自己的契约，写在执行器里就意味着"新增能力要改执行器"，且声明与结果不符时
没人报错。这里钉住新的接线：核心能力取常量表，迁移能力读绑定字段。
"""

from __future__ import annotations

from typing import Any

import pytest

from atst.providers.registry import CapabilityBinding
from atst.providers.result_contract import CORE_RESULT_CONTRACTS, ResultContract
from atst.query import QueryPlanner, QuerySpec
from atst.runtime.executor import _result_contract_for

pytestmark = pytest.mark.unit


class _MigratedBinding:
    executor_name = "_migrated_capability"


class _DedicatedBinding:
    executor_name = "_web_quotes"


def _plan(capability: str, provider: str) -> Any:
    kwargs: dict[str, Any] = {"provider": provider}
    if capability == "bars":
        kwargs.update(symbols="600519", count=2, period="day")
    elif capability in {"quotes", "fund_rank"}:
        kwargs["symbols"] = "600519"
    return QueryPlanner().compile(QuerySpec.build(capability, **kwargs))


def test_core_contract_comes_from_the_constant_table() -> None:
    for capability in ("quotes", "bars"):
        contract = _result_contract_for(_plan(capability, "tencent"), _DedicatedBinding())
        assert contract == CORE_RESULT_CONTRACTS[capability]


def test_migrated_contract_comes_from_the_binding_declaration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    declared = CapabilityBinding(
        capability="fund_rank",
        provider="derived",
        channel="catalog",
        backend="web_session",
        method="fund_rank",
        row_shape="scalar",
        empty_semantics="warn_empty",
    )
    monkeypatch.setattr("atst.providers.binding_for", lambda *_a: declared)

    contract = _result_contract_for(_plan("fund_rank", "derived"), _MigratedBinding())
    assert contract == ResultContract(row_shape="scalar", empty_semantics="warn_empty")


def test_undeclared_and_dedicated_capabilities_keep_legacy_behaviour(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """没声明的行契约不许被默认成 rows：多数迁移能力返回的不是行。"""

    declared = CapabilityBinding(
        capability="fund_rank",
        provider="derived",
        channel="catalog",
        backend="web_session",
        method="fund_rank",
    )
    monkeypatch.setattr("atst.providers.binding_for", lambda *_a: declared)
    assert (
        _result_contract_for(_plan("fund_rank", "derived"), _MigratedBinding()) == ResultContract()
    )

    #: 核心能力的契约取常量表，优先于任何同名迁移绑定：专用执行体不会被
    #: 一个同名绑定声明悄悄改写形状/空语义。
    monkeypatch.setattr("atst.providers.binding_for", lambda *_a: declared)
    assert (
        _result_contract_for(_plan("quotes", "baidu"), _DedicatedBinding())
        == CORE_RESULT_CONTRACTS["quotes"]
    )
