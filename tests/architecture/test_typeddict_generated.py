# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""阶段 6 类型面：``capabilities.pyi`` 必须与 capability schema 同步（A7）。

判据是**派生**的：stub 全文由 :func:`atst._typing.generate.generate_stub` 从
``capability_schemas()`` 现算，与落盘产物逐字对拍。能力实现签名改了却没重新生成，
测试即红——和 ``docs/generated/`` 的生成物纪律一致。

同时钉住 stub 的形状：每项有参数的 capability 都有对应 ``TypedDict``，
且 ``CAPABILITY_KWARGS`` 映射覆盖全部——防止生成器改坏后"自洽地生成空文件"。
"""

from __future__ import annotations

from atst._typing.generate import generate_stub
from atst.providers.schema import capability_schemas


def test_generated_stub_is_current() -> None:
    from pathlib import Path

    stub_path = Path(__file__).resolve().parents[2] / "atst/_typing/capabilities.pyi"
    assert stub_path.exists(), "缺少生成的 .pyi（运行 python -m atst._typing.generate）"
    assert stub_path.read_text(encoding="utf-8") == generate_stub(), (
        "capabilities.pyi 已过期：能力签名变了却没重新生成 stub"
    )


def test_generated_stub_covers_every_parameterized_capability() -> None:
    schemas = capability_schemas()
    parameterized = [
        item["capability"]
        for item in schemas
        if item.get("parameters") and item["parameters"].get("properties")
    ]
    assert parameterized, "没有任何带参数的能力，判据空转"

    stub = generate_stub()
    for cap in parameterized:
        assert f'"""``{cap}`` 的 kwargs 契约' in stub, f"stub 缺少 {cap} 的 TypedDict"
        assert f'"{cap}": ' in stub, f"CAPABILITY_KWARGS 缺少 {cap}"


def test_generator_is_deterministic() -> None:
    """同一份 schema 两次生成必须逐字一致——生成物不许含时间戳等不稳定内容。"""
    assert generate_stub() == generate_stub()
