# Proposal: #11112

## Why
Seven package initializers (`lang`, `lang/en`, `telemetry`, `security`, `dry_run`, `ai/review`, and `ai/benchmark`) maintained hand-written `_ATTR_MAP` dictionaries and `__getattr__` loaders to defer imports, and `output`, `models`, `exceptions`, and `k8s` re-exported submodules eagerly. Python 3.15 supports PEP 810 `lazy from ... import ...` natively.

## What Changes
- Replace `_ATTR_MAP` and `__getattr__` in all seven package initializers (`lang`, `lang/en`, `telemetry`, `security`, `dry_run`, `ai/review`, `ai/benchmark`) with PEP 810 `lazy from ... import ...` statements.
- Convert first-party re-exports in `output/__init__.py`, `models/__init__.py`, `exceptions/__init__.py` (keeping `DevOpsCLIError` and `UnexpectedError` eager for subclassing), and `k8s/__init__.py`, plus heavy first-party imports in `commands/config.py`, to `lazy from ... import ...`.
- Keep third-party imports eager so `test_metrics_prometheus_endpoint` stays unaffected.
- Add `tests/core/test_cli_lazy_imports.py` guarding that none of the seven initializers keeps `_ATTR_MAP` or `__getattr__`, `devops config --help` stays below 500 modules (422), and `devops config show --help` stays below 850 modules (805, down from 992; leaf help emits `HELP_REQUESTS_TOTAL` per #5450).

## Capabilities
- `command-telemetry`: keep #5450's `HELP_REQUESTS_TOTAL` behavior intact on leaf `--help` while deferring unrelated first-party imports.

## Impact
Removes seven hand-written lazy-loader tables and cuts `devops config show --help` from 992 to 805 modules (`config --help` loads 422 modules with `TYPER_USE_RICH=0`).

## Feasibility
Verified on Python 3.15.2, Ruff 0.17.8, and mypy 2.5.0 (`Success: no issues found in 12 source files`), with 348 core tests, `test_metrics_prometheus_endpoint`, and `test_cli_lazy_imports.py` passing.

## Existing Tool Considered
Python 3.15 PEP 810 explicit lazy imports (built into the runtime).
