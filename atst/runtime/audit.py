# Copyright (c) 2026 atst contributors
# Licensed under the MIT License

"""Unified startup audit entrypoint for the provider-first runtime."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any


@dataclass(frozen=True, slots=True)
class RuntimeAuditReport:
    providers: int
    capabilities: int
    bindings: int


@lru_cache(maxsize=1)
def audit_runtime() -> RuntimeAuditReport:
    """Run all structural runtime audits once per process.

    R-6：内核与执行器初始化都会调用本入口，审计结果是纯声明对账（同一进程内
    不会变化），记忆化后两份调用共享同一份报告。``functools.lru_cache`` 不记忆化异常，
    因此审计失败时每次调用仍会重新执行并原样上抛，行为不变。

    This function validates declarations only. It never changes Provider
    selection and never introduces fallback behaviour.

    P0-9：纳入 ``audit_direct_bindings``（绑定表自查，重复/统一可达缺元数据即红）
    与 executor 方法存在性校验——过去这两道闸只在测试里被调用，``executor_name``
    拼错要到运行期才炸裸 ``AttributeError``，三方对账的 unbound/ghost 两向又是
    同源生成的恒空集，形同虚设。
    """

    from .bindings import audit_direct_bindings
    from .capability_audit import audit_capability_bindings
    from .capability_contract import implementation_for
    from .executor import DirectProviderExecutor
    from .provider_audit import audit_provider_registry

    provider_report = audit_provider_registry()
    capability_report = audit_capability_bindings()
    bindings = audit_direct_bindings()

    #: executor 方法存在性：DIRECT_BINDINGS 的 executor_name 必须在
    #: DirectProviderExecutor 上真实可 getattr，拼错名字启动即红。
    missing = sorted(
        {
            binding.executor_name
            for binding in bindings
            if not hasattr(DirectProviderExecutor, binding.executor_name)
        }
    )
    if missing:
        raise RuntimeError(
            f"DIRECT_BINDINGS 引用了 DirectProviderExecutor 上不存在的方法: {missing!r}；"
            f"绑定表与执行体必须同步，运行期裸 AttributeError 不允许发生"
        )

    #: 实现方法存在性（2026-12 复审 A3）：过去只校验 executor 方法，``meta.method``
    #: 拼错要等一次真实请求才炸 ``AttributeError``。这里对每条迁移绑定调用
    #: :func:`implementation_for`——它已经知道每种 backend 该去哪个宿主类取方法，
    #: 本处只负责把缺失当场汇总成启动错误。``web_adapter`` 走 factory 类，单独解析。
    broken = _missing_implementations(implementation_for)
    if broken:
        detail = "; ".join(f"{key} -> {reason}" for key, reason in broken[:5])
        raise RuntimeError(
            f"迁移绑定的实现方法不存在（{len(broken)} 条）: {detail}；"
            f"绑定表 meta.method 与实现类必须同步"
        )

    return RuntimeAuditReport(
        providers=provider_report.providers,
        capabilities=capability_report.migrated_capabilities,
        bindings=capability_report.executable_bindings,
    )


def _missing_implementations(implementation_for: Any) -> list[tuple[tuple[str, str, str], str]]:
    """逐条解析迁移绑定的实现；返回 ``(key, 原因)`` 列表。

    ``implementation_for`` 对手工契约后端（``web_adapter`` / ``composed``）返回
    ``None``：前者仍能经执行器的 :func:`adapter_class_for` 找到宿主类（``factory``
    的解析点仍只有执行器一处，本模块不新增读取者），后者是内核拼装、没有单一方法，
    如实跳过而不是伪造一条判据。
    """

    from ..providers import MIGRATED_BINDINGS
    from .execute_capability import adapter_class_for

    broken: list[tuple[tuple[str, str, str], str]] = []
    for binding in MIGRATED_BINDINGS:
        if binding.backend == "web_session":
            #: ``WebQuoteSession`` 是执行缝上被测试替换的符号（``tests/architecture/
            #: test_dispatch_targets.py`` 会 patch 它来观察注入参数）。审计只量**生产类**：
            #: 源码文件不在 ``sources/session.py`` 的替身跳过，否则一次合法的执行缝替换
            #: 会把 234 条绑定误报成缺失。
            from ..sources.session import WebQuoteSession

            if not _is_production_session(WebQuoteSession):
                continue
            if not hasattr(WebQuoteSession, binding.method):
                broken.append((binding.key, f"WebQuoteSession 缺少方法 {binding.method!r}"))
            continue

        try:
            impl = implementation_for(binding.provider, binding.channel, binding.capability)
        except AttributeError as exc:
            broken.append((binding.key, str(exc)))
            continue
        if impl is not None:
            continue
        if binding.backend != "web_adapter":
            continue
        try:
            target = adapter_class_for(binding.provider, binding.capability)
        except Exception as exc:  # noqa: BLE001 - 解析失败本身就是被审计的分叉
            broken.append((binding.key, f"factory 无法解析: {exc}"))
            continue
        if not hasattr(target, binding.method):
            broken.append((binding.key, f"{target.__name__} 缺少方法 {binding.method!r}"))
    return broken


def _is_production_session(cls: Any) -> bool:
    """判断一个类是不是 ``atst/sources/session.py`` 里的生产实现。"""
    import inspect
    from pathlib import Path

    try:
        source = inspect.getsourcefile(cls) or ""
    except TypeError:  # pragma: no cover - 动态类没有源码
        return False
    return Path(source).as_posix().endswith("atst/sources/session.py")
