# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""能力参数契约：一处生成，四面共用。

背景（见 ``docs/ARCHITECTURE_REVIEW_AND_REFACTOR_2026-12.md`` A3/A4）：

* 217 项能力里只有 10 个 MCP 工具、33 个 CLI 命令有形状；通用面
  （``atst query`` / ``POST /v13/query/{capability}`` / MCP ``query_capability``）
  能触达全部能力，却**没有任何机器可读的参数契约**——调用方只能猜 ``kwargs``。
* 参数校验本来就已经绑定真实签名（``runtime.capability_contract.validate_call``），
  但那份签名只对内、不对外。本模块把它导出来，不引入第二份抄件。

唯一事实源仍是 :data:`atst.providers.MIGRATED_BINDINGS` 与实现签名；这里只做
``inspect.signature → JSON Schema`` 的投影。签名取不到时（``web_adapter`` /
``composed`` 的手工契约）如实标 ``manual=True``，不编造参数。
"""

from __future__ import annotations

import inspect
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from . import binding_for, bindings_for_provider
from .discovery import describe_capability

__all__ = ["capability_schema", "capability_schemas"]

#: 需要由内核/路由层注入、不应出现在「调用方参数」里的形参名。
_INJECTED = frozenset({"self", "cls", "provider", "channel"})

_SIMPLE_TYPES: dict[Any, str] = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean",
    list: "array",
    tuple: "array",
    dict: "object",
}


def _json_default(value: Any) -> Any:
    """把签名默认值折成可 JSON 化的形状；不可表示的默认值不写。"""
    if value is inspect.Parameter.empty or value is None:
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (list, tuple)):
        return list(value)
    if isinstance(value, Mapping):
        return dict(value)
    return None


def _annotation_schema(annotation: Any) -> dict[str, Any]:
    """把类型注解折成 JSON Schema 片段；认不出的注解不写 ``type``。"""
    if annotation is inspect.Parameter.empty or annotation is Any:
        return {}

    origin = getattr(annotation, "__origin__", None)
    args = getattr(annotation, "__args__", ())

    # Optional[X] / X | None：拆掉 None，保留可空标记。
    if origin is not None and type(None) in args:
        inner = tuple(item for item in args if item is not type(None))
        if len(inner) == 1:
            schema = _annotation_schema(inner[0])
            schema["nullable"] = True
            return schema

    # Literal[...]：枚举。
    if str(origin) == "typing.Literal" or type(annotation).__name__ == "_LiteralGenericAlias":
        return {"enum": list(args)}

    if origin in (list, tuple, set, frozenset, Sequence):
        return {"type": "array"}
    if origin in (dict, Mapping):
        return {"type": "object"}

    base = _SIMPLE_TYPES.get(annotation)
    if base is not None:
        return {"type": base}

    # 字符串化的前向引用（from __future__ import annotations）：
    # "str" / "int" / "list[str]" / "str | None" 这类仍能安全识别最外层类型。
    if isinstance(annotation, str):
        text = annotation.strip()
        if "|" in text:
            parts = [part.strip() for part in text.split("|")]
            non_none = [part for part in parts if part not in {"None", "NoneType"}]
            if len(non_none) == 1:
                schema = _annotation_schema(non_none[0])
                if len(non_none) != len(parts):
                    schema["nullable"] = True
                return schema
        if text.startswith("Optional[") and text.endswith("]"):
            inner_text = text[len("Optional[") : -1]
            return {**_annotation_schema(inner_text), "nullable": True}
        head = text.split("[", 1)[0]
        mapping = {
            "str": "string",
            "int": "integer",
            "float": "number",
            "bool": "boolean",
            "list": "array",
            "tuple": "array",
            "set": "array",
            "dict": "object",
            "Mapping": "object",
            "Sequence": "array",
        }
        if head in mapping:
            return {"type": mapping[head]}
        return {}

    return {}


def _parameters_schema(target: Any) -> dict[str, Any]:
    """从一个可调用对象导出 ``parameters`` 段。"""
    try:
        signature = inspect.signature(target)
    except (TypeError, ValueError):
        return {"type": "object", "properties": {}, "additionalProperties": True}

    properties: dict[str, Any] = {}
    required: list[str] = []
    positional: list[str] = []
    accepts_extra = False

    for parameter in signature.parameters.values():
        if parameter.name in _INJECTED:
            continue
        if parameter.kind is inspect.Parameter.VAR_POSITIONAL:
            continue
        if parameter.kind is inspect.Parameter.VAR_KEYWORD:
            accepts_extra = True
            continue

        schema = _annotation_schema(parameter.annotation)
        default = _json_default(parameter.default)
        if default is not None:
            schema["default"] = default
        if parameter.default is inspect.Parameter.empty:
            required.append(parameter.name)

        #: 位置或关键字：CLI / 通用 query 面需要知道哪些能按位置给。
        if parameter.kind in (
            inspect.Parameter.POSITIONAL_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
        ):
            positional.append(parameter.name)

        properties[parameter.name] = schema

    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "positional": positional,
        "additionalProperties": bool(accepts_extra),
    }


def _summary(target: Any) -> str:
    doc = inspect.getdoc(target) or ""
    for line in doc.splitlines():
        line = line.strip()
        if line and not line.startswith(("Parameters", "Returns", "Raises", "-----")):
            return line
    return ""


def _resolve_channel(capability: str, provider: str, requested: str | None) -> str | None:
    """选定一个真实存在的 ``(provider, channel)``；选不到返回 ``None``。"""
    if requested:
        return requested
    candidates = [item for item in bindings_for_provider(provider) if item.capability == capability]
    if not candidates:
        return None
    #: 绑定顺序即声明顺序；同一能力同一 Provider 通常只有一条。
    return candidates[0].channel


def _resolve_impl(provider: str, channel: str, capability: str) -> Any | None:
    """取实现可调用对象；手工契约后端返回 ``None``。"""
    from ..runtime.capability_contract import implementation_for

    try:
        return implementation_for(provider, channel, capability)
    except AttributeError:
        return None


def _manual_factory_target(provider: str, channel: str, capability: str, method: str) -> Any | None:
    """``web_adapter`` 后端：经执行器解析 factory 类，拿到真实签名。

    ``factory`` 字段的解析点只保留在执行器一处（``tests/architecture/test_dispatch_targets``
    钉住），本模块不新增读取者。
    """
    from ..runtime.execute_capability import adapter_class_for

    try:
        cls = adapter_class_for(provider, capability)
    except Exception:  # noqa: BLE001 - 解析失败按手工契约处理，不伪造签名
        return None
    return getattr(cls, method, None)


def capability_schema(
    capability: str,
    *,
    provider: str | None = None,
    channel: str | None = None,
) -> dict[str, Any]:
    """导出一项能力的参数契约。

    Parameters
    ----------
    capability:
        已迁移能力名（大小写不敏感）。
    provider:
        可选；缺省取发现面登记的默认 Provider。
    channel:
        可选；缺省取该 Provider 下第一条声明了该能力的 channel。

    Returns
    -------
    dict
        ``capability`` / ``status`` / ``provider`` / ``channel`` / ``backend`` /
        ``summary`` / ``parameters`` / ``manual``。``parameters`` 是 JSON Schema
        的 object 段（``properties`` / ``required`` / ``additionalProperties``）；
        取不到真实签名时 ``manual=True`` 且 ``parameters`` 为 ``None``。

    Raises
    ------
    ValidationError
        能力名不在发现面内。
    """
    cap = str(capability).strip().lower()
    described = describe_capability(cap)

    #: 核心能力（quotes/bars/snapshot/minute/trades/security_count/security_list）
    #: 在 ``Client.call`` 里**先于**迁移绑定被分派（``api.py:381``），所以契约必须取
    #: ``Client`` 的同名方法签名——即便 ``minute``/``trades`` 另有一条迁移绑定。
    from ..runtime.executor import DEDICATED_CAPABILITIES

    if cap in DEDICATED_CAPABILITIES:
        from ..client.api import Client

        core_impl = getattr(Client, cap, None)
        if callable(core_impl):
            return {
                "capability": cap,
                "status": described.get("status"),
                "provider": described.get("default_provider"),
                "channel": None,
                "backend": "core",
                "summary": _summary(core_impl),
                "parameters": _parameters_schema(core_impl),
                "manual": False,
                "core": True,
            }

    selected_provider = provider or described.get("default_provider")
    if selected_provider is None:
        #: 没有任何可运营 Provider：仍返回描述，但契约缺席。
        return {
            "capability": cap,
            "status": described.get("status"),
            "provider": None,
            "channel": None,
            "backend": None,
            "summary": "",
            "parameters": None,
            "manual": True,
        }

    selected_channel = _resolve_channel(cap, selected_provider, channel)
    if selected_channel is None:
        return {
            "capability": cap,
            "status": described.get("status"),
            "provider": selected_provider,
            "channel": None,
            "backend": None,
            "summary": "",
            "parameters": None,
            "manual": True,
        }

    try:
        meta = binding_for(selected_provider, selected_channel, cap)
    except KeyError:
        return {
            "capability": cap,
            "status": described.get("status"),
            "provider": selected_provider,
            "channel": selected_channel,
            "backend": None,
            "summary": "",
            "parameters": None,
            "manual": True,
        }

    impl = _resolve_impl(selected_provider, selected_channel, cap)
    if impl is None:
        impl = _manual_factory_target(selected_provider, selected_channel, cap, meta.method)

    parameters = _parameters_schema(impl) if impl is not None else None
    return {
        "capability": cap,
        "status": described.get("status"),
        "provider": selected_provider,
        "channel": selected_channel,
        "backend": meta.backend,
        "summary": _summary(impl) if impl is not None else "",
        "parameters": parameters,
        "manual": impl is None,
    }


def capability_schemas(
    capabilities: Iterable[str] | None = None,
) -> tuple[dict[str, Any], ...]:
    """批量导出；缺省导出**发现面全部能力**（核心 + 迁移，按名字排序）。"""
    if capabilities is None:
        from ..client.api import Client

        names = sorted(Client.capabilities())
    else:
        names = [str(item).strip().lower() for item in capabilities]
    return tuple(capability_schema(name) for name in names)
