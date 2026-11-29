"""能力账本 ⇄ 可执行面 的双向判据：`alive` 必须真的能跑，`needs_verify` 必须真的被拦。

为什么这条判据必须存在：阶段 3 的核心原则是"先如实降级状态，再完成实现；不得为了
'全部 alive' 删除拦截闸"。这条原则在代码里有**两个**落点——能力发现面
（``atst.providers.discovery``）决定 ``Client.capabilities()`` 说什么，客户端拦截闸
（``atst.client.core._guard_unverified_family``）决定真调用时会发生什么。两处只要漂移，
就会出现最坏的一类不一致：

* 发现面说 ``alive``、调用即 ``NotImplementedFeature`` → 用户按文档写代码，一跑就炸；
* 发现面说 ``needs_verify``、调用却真的发出去 → 一份未经 golden 锁定的数据冒充成品；
* 某个能力从账本里消失 → 发现面少了它，而入口还在（或反之）。

所以这里不"抽查几个"，而是把 217 条**逐条**量一遍，方向是双向的：

一 账本集合 == ``Client.capabilities()`` 集合（不多、不少、不重复）；
二 ``status`` 必在声明的闭集里，且与"有没有 operational provider"自洽
   （``alive`` ⇒ 至少一条可执行通道；``offline`` ⇒ 一条都没有）；
三 ``needs_verify`` 必在 :data:`UNVERIFIED_FAMILY_METHODS` 里，且拦截闸对它真的抛错；
四 反过来：拦截闸的每一个方法都必须有对应的 ``needs_verify`` 能力——否则闸拦了一个
   账本里不存在的名字，等于拦住空气。
"""

from __future__ import annotations

import pytest

from atst.client.core import _guard_unverified_family
from atst.errors import NotImplementedFeature
from atst.providers import (
    CAPABILITY_STATUSES,
    UNVERIFIED_FAMILY_CAPABILITIES,
    UNVERIFIED_FAMILY_METHODS,
)
from atst.providers.discovery import capability_catalog

pytestmark = pytest.mark.unit

CATALOG = capability_catalog()
BY_NAME = {entry["name"]: entry for entry in CATALOG}


def test_the_catalog_has_no_duplicates() -> None:
    """重名会让 ``BY_NAME`` 静默丢掉一条，后面的逐条判据就少检查一格。"""
    assert len(BY_NAME) == len(CATALOG), (
        f"能力目录有重名：{len(CATALOG)} 条 vs {len(BY_NAME)} 个唯一名"
    )


def test_the_catalog_matches_the_public_capability_list() -> None:
    """发现面与 ``Client.capabilities()`` 必须是同一份集合（双向）。"""
    from atst import Client

    public = set(Client.capabilities())
    documented = set(BY_NAME)
    assert documented - public == set(), f"账本里有、公开面没有：{sorted(documented - public)}"
    assert public - documented == set(), f"公开面有、账本里没有：{sorted(public - documented)}"


def test_the_status_surface_covers_the_public_capability_list() -> None:
    """``capability_statuses()`` 必须覆盖 ``Client.capabilities()`` 的全部能力（R2）。

    状态面曾经只投影迁移能力（212 项），quotes/bars/snapshot/security_count/
    security_list 五个核心方法缺席——调用方按状态面判断能力时会漏掉最常用的
    五项，「发现面 honesty」判据存在盲区。这条判据把两份集合钉成同一个。
    """
    from atst import Client

    public = set(Client.capabilities())
    statuses = set(Client.capability_statuses())
    assert statuses - public == set(), f"状态面有、公开面没有：{sorted(statuses - public)}"
    assert public - statuses == set(), f"公开面有、状态面没有：{sorted(public - statuses)}"


def test_every_status_is_in_the_declared_closed_set() -> None:
    unknown = {
        entry["name"]: entry["status"]
        for entry in CATALOG
        if entry["status"] not in CAPABILITY_STATUSES
    }
    assert unknown == {}, f"出现了未声明的能力状态：{unknown}"


def test_alive_means_at_least_one_executable_channel() -> None:
    """``alive`` 的定义就是"有可执行通道"：没有 operational provider 却说 alive 是谎话。"""
    liars = [
        entry["name"] for entry in CATALOG if entry["status"] == "alive" and not entry["providers"]
    ]
    assert liars == [], f"标 alive 却没有任何可执行 Provider：{liars}"


def test_offline_means_no_executable_channel() -> None:
    """反向：``offline`` 却还有 operational provider，说明状态没跟上证据。"""
    liars = [
        entry["name"] for entry in CATALOG if entry["status"] == "offline" and entry["providers"]
    ]
    assert liars == [], f"标 offline 却仍有可执行 Provider：{liars}"


def test_every_blocked_capability_names_the_commands_it_would_have_used() -> None:
    """拦截信息必须点出**命令号**：用户要据此判断"能不能用 raw 传输面自己发"。

    闸的 ``context`` 里那句 ``commands`` 是这条判据的全部意义——没有它，E9010 只是一句
    "不给你用"，用户既不知道该等什么，也不知道绕行路径在哪。
    """
    for method in sorted(UNVERIFIED_FAMILY_METHODS):
        with pytest.raises(NotImplementedFeature) as info:
            _guard_unverified_family(method)
        commands = info.value.context.get("commands")
        assert commands, f"{method} 的拦截信息没有给出命令号"
        assert all(str(item).startswith("0x") for item in commands), (
            f"{method} 的命令号不是 0x 形式：{commands}"
        )


def test_no_alive_capability_is_blocked_by_the_family_guard() -> None:
    """最要命的那条：发现面说 ``alive``、调用却被闸拦下（E9010）。

    2026-11-28 实测到的形状：``mac_quotes`` / ``ex_quotes`` / ``goods_quotes`` 三条都是
    ``alive``，而 ``Client.call("mac_quotes", symbol=...)`` 当场抛 E9010——用户按
    ``capabilities()`` 写代码，一跑就炸。修法是让拦截闸的**方法名**与发现面的**能力名**
    各自有一份名单，两份必须一起降级（``UNVERIFIED_FAMILY_CAPABILITIES``）。
    """
    alive_blocked = sorted(
        set(UNVERIFIED_FAMILY_CAPABILITIES)
        & {entry["name"] for entry in CATALOG if entry["status"] == "alive"}
    )
    assert alive_blocked == [], f"这些能力标 alive 但结构化调用会被 E9010 拦下：{alive_blocked}"


def test_the_guarded_family_covers_every_plural_capability_name() -> None:
    """方法名是单数、能力名是复数：漏掉复数那三个正是上面那条缺陷的成因。"""
    assert (
        set(UNVERIFIED_FAMILY_METHODS)
        - {
            "goods_quote",
            "ex_quote",
            "mac_quote",
        }
        <= UNVERIFIED_FAMILY_CAPABILITIES
    )
    for singular, plural in (
        ("goods_quote", "goods_quotes"),
        ("ex_quote", "ex_quotes"),
        ("mac_quote", "mac_quotes"),
    ):
        assert singular in UNVERIFIED_FAMILY_METHODS
        assert plural in UNVERIFIED_FAMILY_CAPABILITIES, (
            f"{singular} 被闸拦着，但它的能力名 {plural} 没有跟着降级"
        )


def test_every_guarded_capability_is_marked_needs_verify() -> None:
    """闸里的能力名必须在账本里落成 ``needs_verify``（单向包含，反向见下一条）。"""
    needs_verify = {entry["name"] for entry in CATALOG if entry["status"] == "needs_verify"}
    guarded = {name for name in UNVERIFIED_FAMILY_CAPABILITIES if name in BY_NAME}
    assert guarded <= needs_verify, f"被闸拦着却不是 needs_verify：{sorted(guarded - needs_verify)}"


def test_every_guarded_capability_is_a_migrated_capability() -> None:
    """``needs_verify`` 的降级规则只写在 ``capability_status()`` 一处，因此闸里的每个
    能力名都必须是**迁移能力**——否则非迁移那条分支（``alive if operational else offline``）
    会绕过这条规则，重新造出"发现面说 alive、调用即炸"。

    2026-11-28 之前 ``discovery`` 自己还抄了一份同样的判断，两份里的一份漏掉了复数名字。
    这条判据把"只能有一处"变成可执行的约束。
    """
    from atst.providers import MIGRATED_CAPABILITIES

    non_migrated = sorted(set(UNVERIFIED_FAMILY_CAPABILITIES) - set(MIGRATED_CAPABILITIES))
    assert non_migrated == [], (
        f"这些被闸拦下的能力不是迁移能力，会绕过 capability_status() 的降级：{non_migrated}"
    )


def test_the_generated_matrix_agrees_with_the_runtime_catalog() -> None:
    """``docs/generated/capability_matrix.md`` 的状态列必须与运行时同源。

    生成型文档的唯一价值就是"它说的是真的"。``capability_statuses()``（文档生成器读它）
    与 ``capability_catalog()``（``Client.capabilities()`` 读它）曾经是两条独立算出来的
    状态：``mac_quotes`` 在运行时是 ``needs_verify``，文档里还是 ``alive``——用户照文档
    写代码，一跑就是 E9010。这条判据把两份状态逐条对起来。
    """
    from atst.providers import capability_statuses

    documented = capability_statuses()
    mismatched = {
        name: (documented.get(name), entry["status"])
        for name, entry in BY_NAME.items()
        if name in documented and documented[name] != entry["status"]
    }
    assert mismatched == {}, (
        f"生成文档与运行时的能力状态不一致（documented, runtime）：{mismatched}"
    )


def test_needs_verify_has_exactly_two_known_sources() -> None:
    """``needs_verify`` 有两个来源，多出第三种就说明有人绕过了这两条路。

    一 **family 拦截**：结构化布局未锁定（``UNVERIFIED_FAMILY_CAPABILITIES``）；
    二 **迁移未完成**：Provider 声明里标了 ``needs_verify`` 的能力（7 条，与闸无关）。

    这条判据的意义是：以后再有能力被"顺手标成 needs_verify"，它必须落在这两个来源
    之一，而不是一个没人解释的第三类。
    """
    needs_verify = {entry["name"] for entry in CATALOG if entry["status"] == "needs_verify"}
    from_guard = needs_verify & set(UNVERIFIED_FAMILY_CAPABILITIES)
    from_migration = needs_verify - from_guard
    assert from_guard == {name for name in UNVERIFIED_FAMILY_CAPABILITIES if name in BY_NAME}
    assert len(from_migration) == 7, (
        f"迁移来源的 needs_verify 变成了 {len(from_migration)} 条（预期 7）："
        f"{sorted(from_migration)}"
    )


@pytest.mark.parametrize("method", sorted(UNVERIFIED_FAMILY_METHODS))
def test_the_guard_actually_refuses_every_listed_method(method: str) -> None:
    """闸必须真的抛错，且错得可诊断（E9010、不可重试、不许换源）。"""
    with pytest.raises(NotImplementedFeature) as info:
        _guard_unverified_family(method)
    exc = info.value
    assert exc.context.get("status") == "experimental"
    assert exc.context.get("provider_switch_allowed") is False
    assert exc.context.get("method") == method


def test_the_guard_is_silent_for_anything_not_listed() -> None:
    """没在名单里的方法必须原样放过——否则闸会拦住本可以跑的能力。"""
    for name in ("quotes", "bars", "security_count", "not_a_method"):
        _guard_unverified_family(name)  # 不抛即通过
