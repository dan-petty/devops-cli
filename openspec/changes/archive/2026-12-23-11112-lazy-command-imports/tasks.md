# Tasks

## 1. Behavior

- [x] 1.1 Replace `_ATTR_MAP` and `__getattr__` in the seven package initializers with PEP 810 `lazy from`
  - Verification: `$ .venv/bin/pytest -n 0 -q tests/core/test_cli_lazy_imports.py`
- [x] 1.2 Convert first-party re-exports in `output`, `models`, `exceptions`, `k8s`, and `commands/config.py` to `lazy from`
  - Verification: `$ .venv/bin/mypy src/devops_cli/lang/__init__.py src/devops_cli/lang/en/__init__.py src/devops_cli/telemetry/__init__.py src/devops_cli/security/__init__.py src/devops_cli/dry_run/__init__.py src/devops_cli/ai/review/__init__.py src/devops_cli/ai/benchmark/__init__.py src/devops_cli/output/__init__.py src/devops_cli/models/__init__.py src/devops_cli/exceptions/__init__.py src/devops_cli/k8s/__init__.py src/devops_cli/commands/config.py`
- [x] 1.3 Verify `test_metrics_prometheus_endpoint` and core test suites pass
  - Verification: `$ .venv/bin/pytest -n 0 -q tests/ -k test_metrics_prometheus_endpoint`

## 2. Documents

- [x] 2.1 Archive the OpenSpec change
  - Verification: `$ uv run devops openspec archive 11112-lazy-command-imports`
