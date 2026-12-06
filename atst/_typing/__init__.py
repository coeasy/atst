# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""从 capability schema 派生的类型面（复审 A7 / 阶段 6）。

:mod:`atst._typing.generate` 把 :func:`atst.providers.schema.capability_schemas`
的 JSON Schema 投影成 ``capabilities.pyi`` 里的 ``TypedDict``；本包不参与运行时
路由，只是给 IDE / 类型检查器看的声明面。
"""

from __future__ import annotations

__all__: list[str] = []
