# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""返回形状与空结果语义的**声明层**（复审 A3/D4）。

执行器过去靠两张硬编码能力名单做事：

* ``_DICT_ROW_CAPABILITIES = {"quotes", "bars"}`` —— 决定要不要把行规范成 dict；
* ``if cap == "bars" and not data: _warn_empty_bars(...)`` —— 决定空结果要不要告警。

这两件事都是**能力自身的契约**，不是执行器的常识。把它们写进声明，新增能力就不必
改执行器的 ``if`` 链；声明与结果不符时才有东西可以拒绝。

为什么缺省是 ``any`` / ``allow_empty``
-------------------------------------
复审方案写的是「缺省 dict」。落地时改判：282 条迁移绑定里绝大多数返回的不是行
（标量、汇总 dict、嵌套对象、字符串），一律默认 ``rows`` 会把它们的真实形状判成
违约。这里让**未声明 = 保持历史行为**，只对确有契约的能力显式声明；漏声明不会
造成静默改型，而是由 ``tests/runtime/test_result_contract.py`` 的覆盖判据提醒补齐。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal

RowShape = Literal["rows", "dict", "scalar", "any"]
EmptySemantics = Literal["warn_empty", "allow_empty"]

__all__ = [
    "RowShape",
    "EmptySemantics",
    "ResultContract",
    "CORE_RESULT_CONTRACTS",
]


@dataclass(frozen=True, slots=True)
class ResultContract:
    """一项能力的返回契约。

    ``row_shape="rows"``：结果必须是行列表，且每行能规范成 dict；
    ``"dict"`` / ``"scalar"``：顶层形状声明（供文档与判据使用，不做行规范化）；
    ``"any"``：尚未声明，保持历史行为。

    ``empty_semantics="warn_empty"``：空结果是一次**数据事实**，必须随结果带告警；
    ``"allow_empty"``：空是合法取值（例如筛选无匹配）。
    """

    row_shape: RowShape = "any"
    empty_semantics: EmptySemantics = "allow_empty"


#: 核心能力（没有 ``CapabilityBinding``）的返回契约。
#:
#: 只登记本仓库**确实有明确形状与空结果语义**的两条统一能力；其余核心能力继续
#: 走 ``any``。专用执行体（``security_count`` 等）的标量语义由它自己的签名说明。
CORE_RESULT_CONTRACTS: Mapping[str, ResultContract] = MappingProxyType(
    {
        "quotes": ResultContract(row_shape="rows", empty_semantics="warn_empty"),
        "bars": ResultContract(row_shape="rows", empty_semantics="warn_empty"),
    }
)
