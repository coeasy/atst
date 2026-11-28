"""``Client.f10`` 的入参契约：``filename`` 事实上必填，且必须在**入口**拒绝。

2026-11-28 的真机审计（``labs/live_reaudit_20261128.py``）把这条挖出来的形状是：
``Client.f10("sh600519")``——一个**签名上写着有默认值**的调用——永远失败，因为协议层
把 ``filename`` 编码成 GBK 定长字段，空串无法编码。错误从 ``_encode_gbk_field`` 深处
冒出来，信息是"filename 必须是非空字符串，收到 ''"，``context`` 里没有 capability，
调用方分不清"这是接口契约"还是"我参数写错了"。

判据钉三件事：
一 空串 / 全空白 / 非字符串在**任何 I/O 之前**被拒（构造一个不连网的 ``Client`` 就能验）；
二 拒绝的类别是调用方错误（``E1010``、``retryable=False``），不是上游故障；
三 消息里要**指路**——列目录不是这条 API（那是 ``TdxClient.catalog()`` / ``atst f10``）。
"""

from __future__ import annotations

import asyncio

import pytest

from atst.client.api import Client
from atst.error_envelope import to_error_envelope
from atst.errors import ValidationError

pytestmark = pytest.mark.unit


def _client() -> Client:
    """不触发任何网络的内核客户端：``f10`` 的入参守卫在取数之前就返回。"""
    return Client()


@pytest.mark.parametrize("blank", ["", "   ", "\t"])
def test_a_blank_filename_is_rejected_at_the_boundary(blank: str) -> None:
    with pytest.raises(ValidationError) as info:
        _client().f10("sh600519", filename=blank)
    message = str(info.value)
    assert "filename" in message
    assert "catalog" in message or "atst f10" in message, (
        f"拒绝信息没有指路（列目录该走哪条 API）：{message}"
    )


def test_the_default_argument_is_rejected_too() -> None:
    """``filename`` 的默认值 ``""`` 是个永远失败的默认值：它必须被当成错误当场说清。"""
    with pytest.raises(ValidationError):
        _client().f10("sh600519")


def test_a_non_string_filename_is_rejected() -> None:
    with pytest.raises(ValidationError):
        _client().f10("sh600519", filename=123)  # type: ignore[arg-type]


def test_the_rejection_is_a_client_side_error() -> None:
    """归类必须是"调用方的错"：E1010、不可重试、不允许换源——否则调用方会去重试。"""
    with pytest.raises(ValidationError) as info:
        _client().f10("sh600519")
    envelope = to_error_envelope(info.value)
    assert envelope.code == "E1010"
    assert envelope.http_status == 422
    assert envelope.retryable is False
    assert envelope.capability == "f10", f"信封里没有 capability 上下文：{envelope}"
    payload = envelope.to_dict()
    assert payload.get("provider_switch_allowed") is False, (
        f"拒绝一个必填参数却允许换源重试：{payload}"
    )


def test_the_async_mirror_shares_the_contract() -> None:
    """异步门面是 ``to_thread`` 转调同步版，因此同一个拒绝必须在同一步发生。"""

    async def _call() -> None:
        await _client().f10("sh600519")

    with pytest.raises(ValidationError):
        asyncio.run(_call())
