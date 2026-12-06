# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""复审 D1/D2：会话级预算注入 + 生命周期收口（阶段 2 的行为判据）。

静态判据（``test_session_staticmethod_freeze.py``）只证明"没有 staticmethod"，
这里证明那件事真的带来后果：

1. 取数方法经 ``self._source()`` 造源时，会拿到**本会话**的 client 与 ``timeout``；
2. ``close()`` 会释放本会话创建的源与私有 client，而不是留一个进程级池关不掉；
3. 生产路径不读测试注入缝——``_injected_http()`` 无人 patch 时必须返回 ``None``。
"""

from __future__ import annotations

from typing import Any

import pytest

from atst.sources.session import WebQuoteSession

pytestmark = pytest.mark.unit


class _Source:
    def __init__(self, *, client: Any = None, timeout: float = 99.0, **kwargs: Any) -> None:
        self.client = client
        self.timeout = timeout
        self.kwargs = kwargs
        self.closed = False

    def close(self) -> None:
        self.closed = True


class _NoTimeoutSource:
    def __init__(self, *, client: Any = None) -> None:
        self.client = client


def test_source_factory_receives_session_client_and_budget() -> None:
    session = WebQuoteSession("sina", timeout=1.25)
    created = session._source(_Source, marker="x")

    assert created.client is session._http()
    assert created.timeout == 1.25
    assert created.kwargs == {"marker": "x"}
    assert created in session._sources


def test_source_without_a_timeout_parameter_is_not_forced_to_take_one() -> None:
    session = WebQuoteSession("sina", timeout=1.25)
    created = session._source(_NoTimeoutSource)
    assert isinstance(created, _NoTimeoutSource)


def test_close_releases_every_source_and_the_session_owned_client() -> None:
    session = WebQuoteSession("sina")
    sources = [session._source(_Source) for _ in range(3)]
    http = session._http()

    session.close()

    assert all(src.closed for src in sources)
    assert session._sources == []
    assert session._owned_http is None
    assert http is not session._http(), "close() 后不应复用已释放的 client"


def test_close_is_idempotent() -> None:
    session = WebQuoteSession("sina")
    session._source(_Source)
    session.close()
    session.close()


def test_production_path_does_not_read_the_test_injection_seam() -> None:
    """没人 patch 时 ``_injected_http()`` 必须返回 None，否则会偷用进程级池。"""
    assert WebQuoteSession._injected_http() is None
