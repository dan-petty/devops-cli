# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for missing product Alerting table row in `tests/commands/k8s/test_k8s_check.py`, empty fixture failure in `tests/prometheus/test_k8s_monitoring_alerting.py`, and enabling all `RULE_GROUP_TESTS` in `PROMTOOL_UNIT_TESTS`
  - Verification: `$ uv run pytest -n 0 -q tests/commands/k8s/test_k8s_check.py tests/prometheus/test_k8s_monitoring_alerting.py`
- [x] 1.2 Implement empty-fixture assertion and full `RULE_GROUP_TESTS` execution in `tests/prometheus/test_k8s_monitoring_alerting.py`, and add `namespace: devops` to `tests/fixtures/prometheus_rules/openrouter_reconcile_tests.yaml`
  - Verification: `$ uv run pytest -n 0 -q tests/prometheus/test_k8s_monitoring_alerting.py`
- [x] 1.3 Implement `check_alerting_table` in `src/devops_cli/k8s/check.py` and `--product-dir` wiring in `src/devops_cli/commands/k8s/check.py`
  - Verification: `$ uv run pytest -n 0 -q tests/commands/k8s/test_k8s_check.py`

## 2. Documents

- [x] 2.1 Add the 14 missing active product alert rows to the `## Alerting` table in `k8s/README.md` and regenerate CLI docs
  - Verification: `$ uv run devops docs generate && uv run pytest -n 0 -q tests/commands/k8s/test_k8s_check.py tests/prometheus/test_k8s_monitoring_alerting.py`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
