# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""双异步分层契约：``AsyncTdxClient`` / ``AsyncConnectionPool`` 是**受支持**的底层协议面。

2026-11-28 裁决（docs/PROJECT_REVIEW_AND_COMPATIBLE_REFACTOR.md §0）：legacy async
不再按「待删除」处理，纳入长期维护。这条判据把裁决钉成红绿：

* 构造这两个类**不得**再发 ``DeprecationWarning``——「计划移除」的告警与
  「长期维护」的文档口径不能同时成立；
* 分层边界写在 ``docs/ARCHITECTURE.md``，且两侧各自的定位词都在。
"""

from __future__ import annotations

import warnings
from pathlib import Path

from atst.client import AsyncTdxClient
from atst.transport.async_ import AsyncConnectionPool
from atst.transport.hosts import DEFAULT_HOST_POOL

ROOT = Path(__file__).resolve().parents[2]


def test_constructing_the_async_protocol_faces_is_not_deprecated() -> None:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        AsyncTdxClient(hosts=[DEFAULT_HOST_POOL[0]])
        AsyncConnectionPool([DEFAULT_HOST_POOL[0]], slots_per_host=1)
    deprecated = [item for item in caught if issubclass(item.category, DeprecationWarning)]
    assert deprecated == [], [str(item.message) for item in deprecated]


def test_architecture_documents_both_async_layers() -> None:
    text = (ROOT / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    assert "AsyncTdxClient" in text
    assert "AsyncClient" in text
    #: 分层叙事：业务面 vs 协议面，且明确「长期维护」而不是「待删除」。
    assert "长期维护" in text
