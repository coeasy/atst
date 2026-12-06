# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""``upstream_for`` 不得为缺来源的绑定伪造 ``sina``（2026-12 复审 D3）。

溯源是项目旗舰不变量之一：``provider`` 是路由事实，``upstream`` 是出数事实。
绑定没登记 ``source`` 时，过去回落 ``"sina"``，等于给一条来源不明的数据发通行证。
声明期已拒绝这种绑定（``providers._validate_binding``），执行期必须同样 fail-closed。
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from atst.errors import CompatibilityError
from atst.runtime.execute_capability import upstream_for


def _meta(**overrides: object) -> SimpleNamespace:
    base = {
        "backend": "web_session",
        "source": "eastmoney",
        "provider": "derived",
        "channel": "catalog",
        "capability": "limit_pool",
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def test_explicit_source_is_returned() -> None:
    assert upstream_for(_meta(source="eastmoney")) == "eastmoney"


def test_missing_source_fails_closed() -> None:
    with pytest.raises(CompatibilityError) as excinfo:
        upstream_for(_meta(source=""))
    assert "source" in str(excinfo.value)
    assert excinfo.value.context.get("phase") == "provenance"


def test_non_web_session_backend_has_no_upstream() -> None:
    assert upstream_for(_meta(backend="direct_adapter")) == ""
    assert upstream_for(_meta(backend="tdx_client")) == ""
