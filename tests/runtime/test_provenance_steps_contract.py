"""``ProvenanceStep`` 的入参契约与 ``Provenance.steps`` 的形状约束。

``steps`` 是阶段 2 的追加字段（组合能力的每条子调用各记一格）。它一旦写错，症状是
"溯源看起来有、内容却是错的"——比没有溯源更坏，因为调用方会据此判断数据可信度。
所以这里钉住三件事：

一 每一格的身份三格（capability/provider/channel）非空、``upstream`` 若给则非空白；
二 ``to_dict`` 只在 ``upstream`` 有值时下发该键（wire 形状与 ``Provenance`` 同一口径：
   与 provider 同源时不是 ``null``，而是**没有这个键**）；
三 ``steps`` 只收 ``ProvenanceStep``：混进 dict 或 str 时当场 ``ValueError``，而不是
   等到序列化时在 wire 上炸成 500。
"""

from __future__ import annotations

import pytest

from atst.result import Provenance, ProvenanceKind, ProvenanceStep

pytestmark = pytest.mark.unit


def _provenance(**kwargs: object) -> Provenance:
    base: dict[str, object] = {
        "provider": "derived",
        "channel": "quote",
        "capability": "snapshot",
        "kind": ProvenanceKind.DIRECT,
        "observed_at_ns": 1,
    }
    base.update(kwargs)
    return Provenance(**base)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("field", "value"),
    [("capability", ""), ("provider", ""), ("channel", "")],
)
def test_a_step_requires_its_identity_triple(field: str, value: str) -> None:
    kwargs = {"capability": "bars", "provider": "tdx", "channel": "quote", field: value}
    with pytest.raises(ValueError, match="must not be empty"):
        ProvenanceStep(**kwargs)  # type: ignore[arg-type]


def test_a_blank_upstream_is_rejected() -> None:
    """``upstream`` 要么是真实源名，要么是 ``None``；空白串会让"同源"判断失效。"""
    with pytest.raises(ValueError, match="upstream"):
        ProvenanceStep(capability="bars", provider="derived", channel="quote", upstream="   ")


def test_to_dict_omits_upstream_when_there_is_no_handoff() -> None:
    payload = ProvenanceStep(capability="bars", provider="tdx", channel="quote").to_dict()
    assert payload == {"capability": "bars", "provider": "tdx", "channel": "quote"}
    assert "upstream" not in payload, "与 provider 同源时不该下发一个恒 null 的键"


def test_to_dict_carries_upstream_when_present() -> None:
    payload = ProvenanceStep(
        capability="bars", provider="derived", channel="quote", upstream="sina"
    ).to_dict()
    assert payload["upstream"] == "sina"


def test_steps_only_accept_step_instances() -> None:
    with pytest.raises(ValueError, match="ProvenanceStep"):
        _provenance(steps=({"capability": "bars"},))


def test_steps_default_to_empty_and_are_order_preserving() -> None:
    assert _provenance().steps == ()
    first = ProvenanceStep(capability="quotes", provider="tdx", channel="quote")
    second = ProvenanceStep(capability="bars", provider="tencent", channel="quote")
    provenance = _provenance(steps=(first, second))
    assert [step.capability for step in provenance.steps] == ["quotes", "bars"]
