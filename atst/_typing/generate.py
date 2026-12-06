# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""从 capability schema 生成 ``atst/_typing/capabilities.pyi``（复审 A7 / 阶段 6）。

唯一事实源是 :func:`atst.providers.schema.capability_schemas`——参数契约从实现签名
现读，本模块只做 ``JSON Schema → TypedDict`` 的机械投影，不写第二份能力表。

运行方式::

    python -m atst._typing.generate        # 写文件
    python -m atst._typing.generate --check # CI 判据：生成物是否最新

生成物是 ``.pyi`` stub，只有类型声明、没有运行时代码；它让 IDE 在
``Client.call("limit_pool", pool="zt")`` 处给出 kwargs 补全与类型检查。
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Any

_TYPE_MAP: dict[str, str] = {
    "string": "str",
    "integer": "int",
    "number": "float",
    "boolean": "bool",
    "array": "tuple[Any, ...]",
    "object": "dict[str, Any]",
}

_HEADER = """# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

# GENERATED FILE — do not edit by hand.
# Regenerate: python -m atst._typing.generate
# Source: atst.providers.schema.capability_schemas(), read from live signatures.

from typing import Any, TypedDict

"""
# Ruff's isort wants exactly one blank line after imports in .pyi files.
_HEADER = _HEADER.rstrip("\n") + "\n"


def _identifier(capability: str) -> str:
    """``limit_pool`` → ``LimitPoolKwargs``（稳定、无碰撞）。"""
    parts = re.split(r"[^a-zA-Z0-9]+", capability)
    return "".join(part.capitalize() for part in parts if part) + "Kwargs"


def _annotation(schema: dict[str, Any]) -> str:
    """把 JSON Schema 片段折成类型注解；认不出的注解退到 ``Any``。"""
    kind = schema.get("type")
    if isinstance(kind, str) and kind in _TYPE_MAP:
        return _TYPE_MAP[kind]
    return "Any"


def generate_stub() -> str:
    """现算生成物全文（不落盘）。"""
    from ..providers.schema import capability_schemas

    lines: list[str] = [_HEADER]
    names: list[tuple[str, str]] = []
    for item in capability_schemas():
        params = item.get("parameters")
        if not params or not params.get("properties"):
            continue
        cap = item["capability"]
        cls = _identifier(cap)
        names.append((cap, cls))
        lines.append(f"class {cls}(TypedDict, total=False):")
        lines.append(f'    """``{cap}`` 的 kwargs 契约（由实现签名派生）。"""')
        # Ruff format inserts a blank line after a class docstring in .pyi files.
        lines.append("")
        for prop_name, prop_schema in params["properties"].items():
            key = prop_name if prop_name.isidentifier() else f'"{prop_name}"'
            lines.append(f"    {key}: {_annotation(prop_schema)}")
        lines.append("")

    lines.append("#: 能力名 → kwargs TypedDict 的映射（供 stub 消费者反查）。")
    lines.append("#: 值统一标 Any：TypedDict subclasses 不是 type[TypedDict] 的合法实例。")
    lines.append("CAPABILITY_KWARGS: dict[str, Any] = {")
    for cap, cls in names:
        lines.append(f'    "{cap}": {cls},')
    lines.append("}")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="只检查生成物是否最新")
    args = parser.parse_args(argv)

    stub = generate_stub()
    path = Path(__file__).with_name("capabilities.pyi")
    if args.check:
        if not path.exists():
            print(f"missing generated stub: {path}")
            return 1
        if path.read_text(encoding="utf-8") != stub:
            print(f"stale generated stub: {path} (run python -m atst._typing.generate)")
            return 1
        return 0
    path.write_text(stub, encoding="utf-8")
    print(f"wrote {path} ({len(stub.splitlines())} lines)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
