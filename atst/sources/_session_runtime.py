# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""会话运行期能力的**类型契约**（复审 D1/D2）。

各域 Mixin 被组合进 :class:`atst.sources.session.WebQuoteSession` 后才拿到
``_http`` / ``_source`` 的真实实现；单独看 Mixin 时静态类型检查器不知道这些
成员存在。这里用一个 Protocol 把"会话必须提供什么"声明一次，Mixin 继承它，
运行时实现仍由 ``_SessionBase`` 唯一提供——不复制第二份代码。
"""

from __future__ import annotations

from typing import Any, Protocol


class SessionRuntime(Protocol):
    """Mixin 可用的会话级传输/预算/生命周期接口。"""

    _timeout: float
    _sources: list[Any]
    _owned_http: Any

    def _http(self) -> Any:
        """本会话私有的 HTTP client。"""

    def _source(self, factory: Any, **kwargs: Any) -> Any:
        """经会话创建源：注入 client 与预算，并登记生命周期。"""


__all__ = ["SessionRuntime"]
