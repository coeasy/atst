"""复审 D11：``QuerySpec.options`` 结构化存储，JSON 只在 wire 边界现算。

旧形状存 ``options_json: str``，执行面每次读都 ``json.loads``：
* 明文凭证（wencai cookie）以字符串形式驻留，且浅拷贝曾与调用方共享嵌套结构；
* "存字符串 / 读映射"两个名字容易分叉，``options_json`` 一项改动能被悄悄忽略；
* 不可 JSON 序列化的值要到读取时才炸。

新形状把映射作为唯一存储：不可变、构造期验序列化、JSON 串是派生属性。
"""

from __future__ import annotations

from collections.abc import Mapping

import pytest

from atst.errors import ValidationError
from atst.query import QuerySpec

pytestmark = pytest.mark.unit


def test_options_is_a_read_only_mapping() -> None:
    spec = QuerySpec.build("bars", options={"strict": True, "kwargs": {"a": 1}})
    assert isinstance(spec.options, Mapping)
    assert spec.options["strict"] is True
    with pytest.raises(TypeError):
        spec.options["strict"] = False  # type: ignore[index]


def test_options_json_is_derived_and_canonical() -> None:
    spec = QuerySpec.build("bars", options={"b": 2, "a": 1})
    assert spec.options_json == '{"a":1,"b":2}'
    assert QuerySpec.build("bars", options={"a": 1, "b": 2}).options_json == spec.options_json


def test_unserializable_options_fail_at_build_not_at_read() -> None:
    """不可序列化的值在构造期就拒，不留到执行面读袋时才炸。"""

    with pytest.raises(ValidationError, match="可 JSON 序列化"):
        QuerySpec.build("bars", options={"kwargs": {"bad": object()}})


def test_allow_stale_still_folds_into_the_structural_bag() -> None:
    spec = QuerySpec.build("bars", allow_stale=True)
    assert spec.options["allow_stale"] is True
    assert '"allow_stale":true' in spec.options_json


def test_normalized_keeps_the_same_options_without_json_roundtrip() -> None:
    spec = QuerySpec.build(
        "bars", symbols="600519", count=10, provider="tdx", options={"strict": True}
    )
    normalized = spec.normalized(default_provider="tdx")
    assert normalized.options == spec.options
