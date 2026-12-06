# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""`derived` 的上游分组表必须与 catalog 能力名表**双向**一致（2026-12-05）。

这条守卫此前只以 import 期 `if` 的形式存在：`raise` 那一行永远拿不到覆盖率，
也就没有任何测试证明「漏登记会在 import 期报错」这句话是真的。抽成
`_assert_upstream_coverage` 之后，两种错法各有一条判据。

为什么值得单独钉：`derived` 的 117 条 catalog 能力过去一律标 `upstream=sina`，
实测只有 5 条真走新浪。分组表是「溯源说真话」的唯一登记处，漏一个能力名就会让
那一条绑定退回"没有上游"或落进别的分组，而 `Provenance.upstream` 照样输出——
错得悄无声息。
"""

from __future__ import annotations

import pytest

from atst.providers import derived


def test_real_tables_are_consistent() -> None:
    """真实分组表与能力名表必须严格一一对应（import 期已在跑，这里再钉一次）。"""
    assert set(derived._CATALOG_UPSTREAMS) == set(derived._CATALOG_CAPABILITIES)
    derived._assert_upstream_coverage(derived._CATALOG_CAPABILITIES, derived._CATALOG_UPSTREAMS)


def test_unregistered_capability_is_rejected() -> None:
    """能力名在表里、分组表里没有 → 「缺登记」当场炸。"""
    with pytest.raises(RuntimeError, match="缺登记"):
        derived._assert_upstream_coverage(("a", "b"), {"a": "sina"})


def test_ghost_upstream_is_rejected() -> None:
    """分组表登记了能力名表里没有的能力 → 「多登记」当场炸。"""
    with pytest.raises(RuntimeError, match="多登记"):
        derived._assert_upstream_coverage(("a",), {"a": "sina", "ghost": "eastmoney"})
