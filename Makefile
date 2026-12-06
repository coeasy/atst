.PHONY: help install pre-commit test test-live test-unit test-integration test-bridges test-golden test-slow lint lint-fix type-check clean gates sync audit-originality audit-golden audit-spec audit-reachability audit-adversarial audit-docs docs-gen docs-check benchmark-smoke interface-probe host-audit build publish docker-build docker-run

PYTHON ?= python
PIP = $(PYTHON) -m pip
PYTEST = $(PYTHON) -m pytest
RUFF = $(PYTHON) -m ruff
MYPY = $(PYTHON) -m mypy

help:
	@echo "atst project commands"
	@echo ""
	@echo "Development:"
	@echo "  make install         Install the CI-equivalent dev/test environment"
	@echo "  make pre-commit      Run the aligned fast pre-commit gate subset"
	@echo "  make lint            Ruff lint + format check"
	@echo "  make type-check      mypy with the same CI flags"
	@echo "  make test            Offline test suite with coverage >= 77"
	@echo "  make gates           Run the deterministic PR merge-gate suite"
	@echo "  make docs-gen        Regenerate projection docs under docs/generated/"
	@echo "  make docs-check      Verify projection docs match the workspace"
	@echo ""
	@echo "Operational probes (not PR merge gates):"
	@echo "  make test-live       Run network-marked tests"
	@echo "  make host-audit      Run strict live TDX host-pool audit"
	@echo ""
	@echo "Build/release:"
	@echo "  make build           Isolated wheel+sdist build + clean-venv smoke"
	@echo "  make docker-build    Build and self-test the source Docker image"
	@echo "  make publish         Disabled locally; publish via GitHub Release/OIDC"

install:
	$(PIP) install -e ".[all,dev]" "pre-commit==4.6.2"

pre-commit:
	$(PYTHON) -m pre_commit run --all-files

test:
	$(PYTEST) tests/ -v --tb=short -m "not network" \
		--cov=atst \
		--cov-report=term-missing \
		--cov-report=xml:coverage.xml

test-live:
	$(PYTEST) tests/ -v --tb=short -m "network" --junitxml=reports/live-smoke.xml

test-unit:
	$(PYTEST) tests/unit/ -v --tb=short

test-integration:
	$(PYTEST) tests/unit/test_integration_offline.py -v --tb=short

test-bridges:
	@$(PYTHON) -c "import fastapi" 2>/dev/null || (echo "bridges 门禁需要 fastapi（CI 的 bridges 作业装的是 .[server]）；请先 pip install -e \".[server]\"" && exit 1)
	$(PYTEST) tests/test_bridges.py -v --tb=short

test-golden:
	$(PYTEST) tests/ -v --tb=short -m "golden"

test-slow:
	$(PYTEST) tests/ -v --tb=short -m "slow"

lint:
	$(RUFF) check atst/ tests/ scripts/
	$(RUFF) format --check atst/ tests/ scripts/

lint-fix:
	$(RUFF) check --fix atst/ tests/ scripts/
	$(RUFF) format atst/ tests/ scripts/

type-check:
	$(MYPY) atst/ --ignore-missing-imports --no-error-summary --warn-unused-ignores

audit-originality:
	$(PYTHON) -m atst.tools.check_originality --strict atst/

audit-golden:
	$(PYTHON) -m atst.tools.golden_audit --gate --require-markets \
		--require-kline-categories 0,4,9 --require-payloads

audit-spec:
	$(PYTHON) -m atst.tools.spec_audit --json --strict

audit-reachability:
	$(PYTHON) scripts/audit_reachability.py --strict

audit-adversarial:
	$(PYTEST) tests/adversarial -q --tb=short

audit-docs:
	$(PYTHON) scripts/check_docs_links.py

# 投影型文档（接口表 / Web 源登记表 / capability × provider 矩阵 / 命令账本）
# 的真值只在运行时；`docs-gen` 是唯一写者，`docs-check` 只比对、不写盘。
docs-gen:
	$(PYTHON) scripts/gen_docs.py

docs-check:
	$(PYTHON) scripts/gen_docs.py --check
	$(PYTHON) -m atst._typing.generate --check

benchmark-smoke:
	$(PYTHON) scripts/run_benchmark_smoke.py

host-audit:
	$(PYTHON) scripts/audit_hosts.py --timeout 2 --workers 24 --strict \
		--report audit_report.json --markdown audit_summary.md

# Offline half of the interface surface check. `--help` on every subcommand and
# nested subaction needs no socket, so it can sit inside the deterministic merge
# gate; the call-level probe (scripts/verify_interfaces.py --mode core) lives in
# live-smoke.yml, which tolerates a flaky network but not a broken envelope.
interface-probe:
	$(PYTHON) scripts/verify_interfaces.py --mode argparse

# Local daily cache sync. Deliberately NOT part of `gates`: it opens sockets to
# the TDX hosts and its exit code means "reached the host", not "library sane".
# `--scan` is the separate one-shot path that derivates the code table first.
sync:
	$(PYTHON) scripts/sync_daily_history.py

# Deterministic PR merge gates only. Network probes remain separate by design.
# This mirrors the blocking CI jobs without weakening thresholds or strict flags.
# Every step must resolve on disk; tests/compatibility/test_local_gate_contract.py
# enforces it. v16 Phase 2 deleted atst.native but left native-compat in this
# chain pointing at the removed test file, so `make gates` failed for contributors.
gates: lint type-check test test-bridges audit-golden audit-spec audit-adversarial audit-reachability audit-originality benchmark-smoke interface-probe audit-docs docs-check
	@echo "ALL DETERMINISTIC GATES PASSED"

build:
	$(PYTHON) scripts/build_package.py --smoke

# PyPI publishing is intentionally centralized in .github/workflows/wheels.yml,
# where tag/version identity, 15-cell wheel smoke, extras/sdist verification and OIDC
# trusted publishing are enforced. A local twine shortcut would bypass those gates.
publish:
	@echo "Direct local publishing is disabled. Push a matching vX.Y.Z tag to use the release workflow."
	@exit 2

docker-build:
	docker build -t atst:latest .

docker-run:
	docker run --rm atst:latest atst --help

clean:
	rm -rf __pycache__/ atst/__pycache__/ atst/*/__pycache__/
	rm -rf .pytest_cache/ .mypy_cache/ .ruff_cache/
	rm -rf build/ dist/ release-dist/ *.egg-info/
	rm -rf .coverage htmlcov/ reports/
	rm -f coverage.xml audit_report.json audit_summary.md host_audit_report.json
	rm -f benches/results/ci_smoke.json benches/results/ci_time_smoke.json
