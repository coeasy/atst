from __future__ import annotations

import ast
import re
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]

#: workflow 命令行里写死的仓内路径（与 Makefile 侧同一判定）。
_REPO_PATH_TOKENS = re.compile(r"(?:tests|scripts|atst)/[A-Za-z0-9_/]+\.py")

#: job 边界（YAML 顶层 `jobs:` 下的两级缩进键）。
_WORKFLOW_JOB = re.compile(r"^  ([A-Za-z0-9_-]+):\s*$", re.M)

#: 只有 checkout 之后才存在于 runner 工作目录的仓内路径。
_REPO_FILE_TOKEN = re.compile(r"(?:docs/|scripts/|tests/|atst/|\.github/|pyproject\.toml|Makefile)")


def _workflow(name: str) -> str:
    return (_ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")


def test_no_workflow_references_a_nonexistent_repository_path() -> None:
    """workflow 里写死的仓内路径必须存在。

    旧版只查 `--manifest-path`，于是 native.yml 在 v16 Phase 2 删掉 `atst/native.py`
    与它的契约测试之后仍然"合法"。该 job 是 PR 阻塞项：`compileall -q <不存在的路径>`
    **打印 "Can't list" 却退出 0**，静默通过后才由 pytest 以退出码 4 固定失败。
    """
    missing: list[str] = []
    for path in sorted((_ROOT / ".github" / "workflows").glob("*.yml")):
        text = path.read_text(encoding="utf-8")
        for relative in _REPO_PATH_TOKENS.findall(text):
            if not (_ROOT / relative).is_file():
                missing.append(f"{path.name}: {relative}")

    assert missing == [], f"workflow 引用磁盘上不存在的仓内路径：{missing}"


def test_any_workflow_manifest_path_points_to_a_repository_file() -> None:
    workflows = (_ROOT / ".github" / "workflows").glob("*.yml")
    missing: list[str] = []
    pattern = re.compile(r"--manifest-path\s+([^\s\\]+)")

    for path in workflows:
        text = path.read_text(encoding="utf-8")
        for match in pattern.finditer(text):
            relative = match.group(1).strip("'\"")
            if "${{" in relative:
                continue
            if not (_ROOT / relative).is_file():
                missing.append(f"{path.name}: {relative}")

    assert missing == []


def test_main_test_matrix_uses_declared_dev_dependency_ssot() -> None:
    workflow = _workflow("ci.yml")

    assert 'python -m pip install -e ".[all,dev]"' in workflow
    assert "pip install pytest pytest-cov" not in workflow


def test_static_and_auxiliary_test_jobs_use_declared_dev_toolchain() -> None:
    workflow = _workflow("ci.yml")

    assert workflow.count('python -m pip install -e ".[dev]"') >= 4
    assert "pip install ruff" not in workflow
    assert "pip install mypy" not in workflow
    assert "run: pytest tests/test_bridges.py" not in workflow
    assert "run: python -m pytest tests/test_bridges.py" in workflow


def test_bridge_audit_installs_the_optional_face_it_exercises() -> None:
    """贯通审计必须装上它要验收的可选面。

    ``tests/test_bridges.py::test_17_http_server`` 验收
    ``atst.server.runtime_http.create_runtime_app()`` 的路由表，而 ``fastapi`` 是
    **惰性**导入的可选依赖（住在 ``server`` extra 里）：只装 ``.[dev]`` 时该用例以
    ``ModuleNotFoundError -> RuntimeError`` 直接失败。2026-09-28 的 CI 首跑就是这么红的
    （此前每一次运行都被 GitHub Actions 计费拦在"job 未启动"，这一格从未被真跑到）。
    ``.[dev]`` 那一行必须原样保留——上面那条计数判据钉着它。
    """
    workflow = _workflow("ci.yml")
    bridges = workflow.split("  bridges:", 1)[1].split("  golden-gate:", 1)[0]

    assert 'python -m pip install -e ".[dev]"' in bridges
    assert 'python -m pip install -e ".[server]"' in bridges
    assert "tests/test_bridges.py" in bridges


def test_blocking_workflows_cancel_only_obsolete_same_event_heads() -> None:
    ci = _workflow("ci.yml")

    assert (
        "group: ci-${{ github.event_name }}-${{ github.event.pull_request.number || github.ref }}"
        in ci
    )
    assert "cancel-in-progress: true" in ci
    assert "timeout-minutes:" in ci


def test_coverage_artifact_is_generated_required_and_preserved_on_failure() -> None:
    workflow = _workflow("ci.yml")
    test_job = workflow.split("  test:", 1)[1].split("  originality:", 1)[0]

    assert "--cov-fail-under" not in test_job
    assert "--cov-report=term-missing" in test_job
    assert "--cov-report=xml:coverage.xml" in test_job
    assert "path: coverage.xml" in test_job
    assert "if-no-files-found: error" in test_job
    assert "- name: Upload coverage\n        if: always()" in test_job
    assert "retention-days: 14" in test_job


def test_main_ci_uses_shared_deterministic_checks_and_only_monday_schedule() -> None:
    workflow = _workflow("ci.yml")

    assert "cron: '0 8 * * 1'" in workflow
    assert "cron: '0 9 * * 3'" not in workflow
    assert "host-audit:" not in workflow
    assert "python scripts/run_benchmark_smoke.py" in workflow
    assert "python scripts/check_docs_links.py" in workflow


def test_host_audit_is_separate_bounded_strict_operational_workflow() -> None:
    workflow = _workflow("host-audit.yml")

    assert "pull_request:" not in workflow
    assert "workflow_dispatch:" in workflow
    assert "cron: '0 9 * * 3'" in workflow
    assert "group: host-audit" in workflow
    assert "cancel-in-progress: true" in workflow
    assert "timeout-minutes: 20" in workflow
    assert "--strict" in workflow
    assert "if: always()" in workflow
    assert "actions: write" not in workflow
    assert "audit_report.json" in workflow
    assert "audit_summary.md" in workflow
    assert "retention-days: 14" in workflow


def test_release_builds_once_then_uses_shared_verifier_and_same_wheel_matrix() -> None:
    workflow = _workflow("wheels.yml")

    assert "cibuildwheel" not in workflow
    assert "ubuntu-24.04-arm" not in workflow
    assert "python -m build" in workflow
    assert "python scripts/build_package.py --verify-only --dist-out dist" in workflow
    assert "python -m twine check dist/*" not in workflow
    assert "import zipfile" not in workflow
    assert "os: [ubuntu-latest, macos-latest, windows-latest]" in workflow
    assert "python-version: ['3.10', '3.11', '3.12', '3.13', '3.14']" in workflow
    assert "--only-binary=:all: atst" in workflow
    assert "joinpath('py.typed').is_file()" in workflow
    assert "ConnectionPool.request.__module__ == 'atst.transport.pool'" in workflow
    assert "AsyncConnectionPool.request.__module__ == 'atst.transport.async_'" in workflow


def test_artifact_only_smoke_does_not_enable_setup_python_dependency_cache() -> None:
    workflow = _workflow("wheels.yml")
    smoke = workflow.split("  smoke-install:", 1)[1].split("  extras-install:", 1)[0]

    assert "actions/checkout" not in smoke
    assert "actions/download-artifact@d3f86a106a0bac45b974a628896c90dbdf5c8093" in smoke
    assert "actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065" in smoke
    assert "cache: 'pip'" not in smoke


def test_release_publishes_once_only_after_draft_release_is_ready() -> None:
    workflow = _workflow("wheels.yml")
    preflight = workflow.split("  pypi-preflight:", 1)[1].split("  publish-pypi:", 1)[0]
    publish = workflow.split("  publish-pypi:", 1)[1].split("  verify-pypi:", 1)[0]

    assert (
        workflow.count("pypa/gh-action-pypi-publish@dc37677b2e1c63e2034f94d8a5b11f265b73ba33") == 1
    )
    assert "needs: [build-dist, prepare-release, pypi-preflight]" in publish
    assert "needs.pypi-preflight.outputs.exists != 'true'" in publish
    assert "environment: pypi" in publish
    assert "id-token: write" in publish
    assert "actions/checkout" not in publish
    assert "scripts/check_pypi_release.py" in preflight
    assert "github.event_name == 'push'" in preflight
    assert "startsWith(github.ref, 'refs/tags/v')" in preflight
    assert "id-token: write" not in preflight


def test_pypi_oidc_job_only_downloads_and_publishes_prepared_artifacts() -> None:
    workflow = _workflow("wheels.yml")
    publish = workflow.split("  publish-pypi:", 1)[1].split("  verify-pypi:", 1)[0]
    build = workflow.split("  build-dist:", 1)[1].split("  smoke-install:", 1)[0]
    verify = workflow.split("  verify-pypi:", 1)[1].split("  publish-docker:", 1)[0]

    assert "name: pypi-dist" in build
    assert "name: pypi-dist" in publish
    assert "id-token: write" not in verify
    assert "--require-existing" in verify
    assert "python scripts/check_pypi_release.py" in verify
    assert "actions/checkout" not in publish
    assert "run:" not in publish


def test_release_assets_are_attached_to_a_draft_before_publication() -> None:
    workflow = _workflow("wheels.yml")
    release_assets = workflow.split("  prepare-release:", 1)[1].split("  pypi-preflight:", 1)[0]

    assert "needs: [build-dist, smoke-install, extras-install, sdist-rebuild]" in release_assets
    assert "name: python-dist" in release_assets
    assert "contents: write" in release_assets
    assert "SHA256SUMS.txt" in release_assets
    assert "gh release create" in release_assets
    assert "--draft" in release_assets
    assert "gh release upload" in release_assets
    assert "--clobber" in release_assets
    assert "python -m build" not in release_assets


def test_release_is_serialized_and_all_external_jobs_are_time_bounded() -> None:
    workflow = _workflow("wheels.yml")

    assert "group: python-release-${{ github.ref }}" in workflow
    assert "cancel-in-progress: false" in workflow
    assert "timeout-minutes: 20" in workflow
    assert "timeout-minutes: 10" in workflow
    assert "timeout-minutes: 45" in workflow
    assert "retention-days: 14" in workflow


def test_release_docker_reuses_artifact_only_after_pypi_succeeds() -> None:
    workflow = _workflow("wheels.yml")
    docker = workflow.split("  publish-docker:", 1)[1].split("  publish-release:", 1)[0]

    assert "needs: [build-dist, prepare-release, verify-pypi]" in docker
    assert "vars.PUBLIC_RELEASE == 'true'" in docker
    assert "name: python-dist" in docker
    assert "path: release-dist" in docker
    assert "file: Dockerfile.release" in docker
    assert "docker/build-push-action@10e90e3645eae34f1e60eeb005ba3a3d33f178e8" in docker


def test_release_identity_uses_tag_push_and_canonical_version_source() -> None:
    workflow = _workflow("wheels.yml")
    build = workflow.split("  build-dist:", 1)[1].split("  smoke-install:", 1)[0]

    assert "push:" in workflow
    assert "tags:" in workflow
    assert "- 'v*'" in workflow
    assert "Resolve and verify canonical release identity" in build
    assert "RELEASE_TAG: ${{ github.ref_name }}" in build
    assert "from scripts.build_package import _declared_version" in build
    assert "version = _declared_version()" in build
    assert 'expected = f"v{version}"' in build
    assert "python scripts/build_package.py --verify-only --dist-out dist" in build
    assert "release:" not in workflow.split("on:", 1)[1].split("permissions:", 1)[0]


def test_scheduled_live_smoke_is_bounded_truthful_and_always_emits_junit() -> None:
    workflow = _workflow("live-smoke.yml")

    assert "pull_request:" not in workflow
    assert "continue-on-error" not in workflow
    assert "cron: '0 1 * * *'" in workflow
    assert "group: live-smoke" in workflow
    assert "cancel-in-progress: true" in workflow
    assert "timeout-minutes: 30" in workflow
    assert 'python -m pip install -e ".[all,dev]"' in workflow
    assert '-m "network"' in workflow
    assert "--junitxml=reports/live-smoke.xml" in workflow
    assert "if: always()" in workflow
    assert "path: reports/live-smoke.xml" in workflow
    assert "retention-days: 14" in workflow


#: G4 的核心链探针：流水线上唯一真发 7709 包的那族判据。
_CORE_CHAIN_PROBE = _ROOT / "tests" / "live" / "test_tdx_core_chain.py"


def test_live_smoke_runs_a_7709_probe_inside_the_trading_session() -> None:
    """调度必须落在 A 股盘中，并且盘中有可执行的 7709 判据（G4）。

    只有 01:00 UTC（北京 09:00，开盘前）的调度照不到盘中：那一刻既没有"正在形成的
    分钟 K 线"，`quotes` 给的也只是昨收。探针本身在 ``tests/live/``，被 ``-m
    network`` 选中——这两件事都由本判据钉住，缺一条就红。
    """
    workflow = _workflow("live-smoke.yml")

    assert "cron: '30 2 * * 1-5'" in workflow  # 02:30 UTC = 北京 10:30，上午时段

    assert _CORE_CHAIN_PROBE.is_file(), "7709 核心链探针被删除，live-smoke 将无声退化为纯 web 探针"
    probe = _CORE_CHAIN_PROBE.read_text(encoding="utf-8")
    assert "pytestmark = pytest.mark.network" in probe
    assert 'provider="tdx"' in probe, "探针未钉住 tdx，可能测到的是别的 Provider"
    for capability in ("security_count", "bars", "quotes", "snapshot"):
        assert capability in probe, f"探针漏了核心链的一格：{capability}"


def test_the_7709_probe_fails_instead_of_skipping_when_the_chain_is_down() -> None:
    """探针的每一条 ``pytest.skip`` 都必须由"此刻不适用"触发，而不是由异常触发。

    把网络失败写成 skip 是 G4 的原始形状：主站全体下线时流水线仍然全绿。这里按
    AST 走，抓的是"异常处理块里的 skip"——那种 skip 与链路健康无关，只与运行环境
    有关，正是让探针变成安慰剂的写法。
    """
    tree = ast.parse(_CORE_CHAIN_PROBE.read_text(encoding="utf-8"))
    parents: dict[ast.AST, ast.AST] = {
        child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)
    }

    def is_skip(node: ast.AST) -> bool:
        return (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "skip"
        )

    def guarded_by_clock(node: ast.AST) -> bool:
        parent = parents.get(node)
        while parent is not None:
            if isinstance(parent, ast.If) and "in_trading_session" in ast.unparse(parent.test):
                return True
            parent = parents.get(parent)
        return False

    skipped_from_handlers = [
        node.lineno
        for handler in ast.walk(tree)
        if isinstance(handler, ast.ExceptHandler)
        for node in ast.walk(handler)
        if is_skip(node)
    ]
    skips = [node for node in ast.walk(tree) if is_skip(node)]

    assert skips, "探针一条 skip 也没有——休市时那条盘中断言怎么办？"
    assert all(guarded_by_clock(node) for node in skips), (
        "探针出现了不由交易时段门控的 skip："
        f"{[node.lineno for node in skips if not guarded_by_clock(node)]}"
    )
    assert skipped_from_handlers == [], (
        f"探针把网络失败吞成了 skip（行 {skipped_from_handlers}）——主站下线时这条流水线必须红"
    )


def test_release_verifies_all_extras_and_sdist_rebuild_before_draft_release() -> None:
    workflow = _workflow("wheels.yml")

    assert "  extras-install:" in workflow
    assert "atst[all]" in workflow
    assert "python -m pip check" in workflow
    assert "  sdist-rebuild:" in workflow
    assert "python -m pip wheel --no-deps --wheel-dir rebuilt dist/*.tar.gz" in workflow
    assert "SHA256SUMS.txt" in workflow


def test_release_is_public_only_after_external_surfaces_finish() -> None:
    workflow = _workflow("wheels.yml")
    publish = workflow.split("  publish-release:", 1)[1]

    assert (
        "[build-dist, prepare-release, pypi-preflight, publish-pypi, verify-pypi, publish-docker]"
        in publish
    )
    assert "always()" in publish
    assert "gh release edit" in publish
    assert "--draft=false" in publish


def test_release_retry_is_idempotent_and_hash_verified() -> None:
    workflow = _workflow("wheels.yml")

    assert "scripts/check_pypi_release.py" in workflow
    assert "already_published" in workflow
    assert "gh release download" in workflow
    assert "sha256sum -c SHA256SUMS.txt" in workflow
    assert "cmp dist/SHA256SUMS.txt published/SHA256SUMS.txt" in workflow
    assert "needs.pypi-preflight.outputs.exists != 'true'" in workflow


def test_prerelease_detection_uses_pep440_not_tag_punctuation() -> None:
    workflow = _workflow("wheels.yml")
    build = workflow.split("  build-dist:", 1)[1].split("  smoke-install:", 1)[0]

    assert "from packaging.version import Version" in build
    assert "parsed.is_prerelease" in build
    assert "parsed.is_devrelease" in build
    assert "parsed.is_postrelease" in build
    assert "parsed.local is not None" in build
    assert "contains(github.ref_name, '-')" not in workflow
    assert "needs.build-dist.outputs.is_prerelease == 'false'" in workflow


def test_release_source_must_be_main_reachable_and_repasses_deterministic_gates() -> None:
    workflow = _workflow("wheels.yml")
    source = workflow.split("  release-source:", 1)[1].split("  release-live-core:", 1)[0]
    live = workflow.split("  release-live-core:", 1)[1].split("  build-dist:", 1)[0]
    build = workflow.split("  build-dist:", 1)[1].split("  smoke-install:", 1)[0]

    assert "fetch-depth: 0" in source
    assert "git fetch --no-tags origin main:refs/remotes/origin/main" in source
    assert 'git merge-base --is-ancestor "$GITHUB_SHA" origin/main' in source
    assert 'python -m pip install -e ".[all,dev]"' in source
    assert "run: make gates" in source
    #: 阶段 6「发布前」：同一个 release commit 上必须再跑一遍 live 核心矩阵，且
    #: 用 strict-alive——发布不接受 NETWORK/OFFLINE 作为成功（诊断跑才允许宽松）。
    assert "--strict-alive" in live, "发布 live 门禁退回了宽松口径：NETWORK/OFFLINE 会被当成功"
    assert "tests/live/test_tdx_core_chain.py" in live
    assert "tests/live/test_service_faces_live.py" in live
    #: 打包必须等两道门都绿：确定性门禁 + live 核心矩阵。
    assert "needs: [release-source, release-live-core]" in build


def test_release_actions_are_immutable_sha_pinned() -> None:
    workflow = _workflow("wheels.yml")
    forbidden = (
        "actions/checkout@v",
        "actions/setup-python@v",
        "actions/upload-artifact@v",
        "actions/download-artifact@v",
        "pypa/gh-action-pypi-publish@release/",
        "docker/setup-qemu-action@v",
        "docker/setup-buildx-action@v",
        "docker/login-action@v",
        "docker/metadata-action@v",
        "docker/build-push-action@v",
    )
    assert all(token not in workflow for token in forbidden)


def test_sdist_release_docs_are_not_version_hardcoded() -> None:
    pyproject = (_ROOT / "pyproject.toml").read_text(encoding="utf-8")

    assert '"docs/releases/*.md"' in pyproject
    assert '"docs/releases/v1.0.0.md"' not in pyproject


def test_docker_publication_is_explicitly_optional() -> None:
    workflow = _workflow("wheels.yml")
    docker = workflow.split("  publish-docker:", 1)[1].split("  publish-release:", 1)[0]
    publish = workflow.split("  publish-release:", 1)[1]

    assert "vars.PUBLIC_RELEASE == 'true'" in docker
    assert "vars.PUBLISH_DOCKER == 'true'" in docker
    assert "needs.publish-docker.result == 'skipped'" in publish


def test_release_build_is_byte_reproducible_and_uses_commit_epoch() -> None:
    workflow = _workflow("wheels.yml")
    build = workflow.split("  build-dist:", 1)[1].split("  smoke-install:", 1)[0]

    assert "SOURCE_DATE_EPOCH" in build
    assert 'git log -1 --format=%ct "$GITHUB_SHA"' in build
    assert "python -m build --outdir dist-repro" in build
    assert "cmp dist/*.whl dist-repro/*.whl" in build
    assert "cmp dist/*.tar.gz dist-repro/*.tar.gz" in build


def test_publications_require_supply_chain_attestations() -> None:
    workflow = _workflow("wheels.yml")

    assert "attestations: true" in workflow
    assert "provenance: mode=max" in workflow
    assert "sbom: true" in workflow


def test_release_metadata_is_stable_auditable_and_checked_on_retry() -> None:
    workflow = _workflow("wheels.yml")
    build = workflow.split("  build-dist:", 1)[1].split("  smoke-install:", 1)[0]
    prepare = workflow.split("  prepare-release:", 1)[1].split("  pypi-preflight:", 1)[0]

    assert "RELEASE-METADATA.json" in build
    assert '"repository": os.environ["GITHUB_REPOSITORY"]' in build
    assert '"commit": os.environ["GITHUB_SHA"]' in build
    assert '"version": os.environ["RELEASE_VERSION"]' in build
    assert '"source_date_epoch": os.environ["SOURCE_DATE_EPOCH"]' in build
    assert '"run_id"' not in build
    assert '"run_attempt"' not in build
    assert "RELEASE-METADATA.json" in prepare
    assert "cmp dist/RELEASE-METADATA.json published/RELEASE-METADATA.json" in prepare
    assert ".assets | length" in prepare


def test_release_requires_versioned_docs_and_post_publish_pypi_readback() -> None:
    workflow = _workflow("wheels.yml")
    build = workflow.split("  build-dist:", 1)[1].split("  smoke-install:", 1)[0]
    verify = workflow.split("  verify-pypi:", 1)[1].split("  publish-docker:", 1)[0]

    assert 'Path(f"docs/releases/v{version}.md")' in build
    assert 'f"## [{version}]"' in build
    assert "--require-existing" in verify
    assert "for attempt in 1 2 3 4 5" in verify
    assert "sleep $((attempt * 2))" in verify


def test_all_workflow_actions_are_immutable_sha_pinned() -> None:
    pattern = re.compile(r"^\s*-?\s*uses:\s*([^\s#]+)", re.MULTILINE)
    offenders: list[str] = []

    for path in sorted((_ROOT / ".github" / "workflows").glob("*.yml")):
        workflow = path.read_text(encoding="utf-8")
        for action in pattern.findall(workflow):
            if action.startswith("./"):
                continue
            if "@" not in action:
                offenders.append(f"{path.name}: {action} (missing ref)")
                continue
            ref = action.rsplit("@", 1)[1]
            if re.fullmatch(r"[0-9a-f]{40}", ref) is None:
                offenders.append(f"{path.name}: {action}")

    assert offenders == [], (
        "workflow third-party actions must use immutable 40-char commit SHAs: "
        + "; ".join(offenders)
    )


def test_published_github_release_can_be_promoted_idempotently_to_public_surfaces() -> None:
    workflow = _workflow("wheels.yml")
    preflight = workflow.split("  pypi-preflight:", 1)[1].split("  publish-pypi:", 1)[0]
    pypi = workflow.split("  publish-pypi:", 1)[1].split("  verify-pypi:", 1)[0]
    docker = workflow.split("  publish-docker:", 1)[1].split("  publish-release:", 1)[0]

    assert "vars.PUBLIC_RELEASE == 'true'" in preflight
    assert "needs.prepare-release.outputs.already_published != 'true'" not in docker
    assert "needs.pypi-preflight.outputs.exists != 'true'" in pypi


def test_live_smoke_covers_operational_web_core_defaults() -> None:
    probe = _ROOT / "tests" / "live" / "test_web_core_defaults.py"

    assert probe.is_file(), "minute/trades operational default live probe was removed"
    text = probe.read_text(encoding="utf-8")
    assert "pytestmark = pytest.mark.network" in text
    assert 'Client(default_provider="tdx")' in text
    assert 'result.meta.provider == "tencent"' in text
    assert "test_minute_omitted_provider_reaches_live_operational_default" in text
    assert "test_trades_omitted_provider_reaches_live_operational_default" in text
    assert "pytest.skip" in text and "_in_trading_session" in text


def test_cross_platform_test_command_is_shell_neutral() -> None:
    workflow = _workflow("ci.yml")
    test_job = workflow.split("\n  test:", 1)[1].split("\n  originality:", 1)[0]
    run_tests = test_job.split("- name: Run tests", 1)[1].split("- name: Upload coverage", 1)[0]

    assert "windows-latest" in test_job
    assert "run: >-" in run_tests
    assert re.search(r"\\\s*\n", run_tests) is None
    assert "--cov=atst" in run_tests


def test_release_body_comes_from_the_gated_release_note() -> None:
    """发布正文必须用 `docs/releases/v<version>.md`，而不是 `--generate-notes`。

    那份文件是 `release-source` job 的硬性检查项（缺了直接失败），里面写的是"为什么重要 /
    升级步骤 / 验证方式"；`--generate-notes` 只产出一行 compare 链接，等于把已经写好、
    而且已经被门禁要求存在的说明丢掉。v2.1.0 首次发布时就是这样丢的：release body 只剩
    `**Full Changelog**: compare/v2.0.0...v2.1.0`。
    """
    workflow = _workflow("wheels.yml")
    # 只看可执行行：注释里提到 `--generate-notes`（说明为什么不用它）不算用法。
    code_lines = [line for line in workflow.splitlines() if not line.lstrip().startswith("#")]
    code = "\n".join(code_lines)
    assert "--notes-file" in code, "release body 未使用仓内发布说明"
    assert "--generate-notes" not in code, (
        "--notes-file 与 --generate-notes 互斥，二者同时出现会让 gh 报错或静默覆盖"
    )
    assert "docs/releases/${TAG_NAME}.md" in code, "notes-file 路径必须跟着 tag 走"
    # 路径必须真的存在：tag 与 `_version.py` 一致，所以 v<version>.md 就是本次的文件。
    version_file = (_ROOT / "atst" / "_version.py").read_text(encoding="utf-8")
    version = re.search(r'__version__\s*=\s*"([^"]+)"', version_file)
    assert version is not None
    assert (_ROOT / "docs" / "releases" / f"v{version.group(1)}.md").is_file()


def test_jobs_reading_repo_files_check_out_the_source() -> None:
    """用到仓内文件的 job 必须先 checkout，否则只在真发布时才炸。

    v2.2.0 的 Run #24 就是活教材：`prepare-release` 只下载 artifact，没有 checkout；
    上一条判据让它改用 `docs/releases/v2.2.0.md` 当发布正文后，`test -f` 在空工作目录
    里秒败，PyPI / Docker / GitHub Release 全部级联跳过。Re-run 还会复用旧 SHA 的
    workflow 文件，只能删 tag 重推重跑——代价远大于这里的一行判据。
    """
    offenders: list[str] = []
    for path in sorted((_ROOT / ".github" / "workflows").glob("*.yml")):
        parts = _WORKFLOW_JOB.split(path.read_text(encoding="utf-8"))
        for index in range(1, len(parts), 2):
            name, body = parts[index], parts[index + 1]
            code = "\n".join(
                line for line in body.splitlines() if not line.lstrip().startswith("#")
            )
            if _REPO_FILE_TOKEN.search(code) and "actions/checkout@" not in body:
                offenders.append(f"{path.name}:{name}")

    assert offenders == [], f"job 用到仓内文件却没有 checkout：{offenders}"

    # 直接钉住事故 job：即便以后扫描口径收窄，这个 job 也不能再丢 checkout。
    prepare = (
        _workflow("wheels.yml").split("  prepare-release:", 1)[1].split("  pypi-preflight:", 1)[0]
    )
    assert "actions/checkout@" in prepare
    assert "docs/releases/${TAG_NAME}.md" in prepare
