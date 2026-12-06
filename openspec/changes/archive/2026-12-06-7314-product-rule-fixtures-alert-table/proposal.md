# Proposal: #7314

## Why

In `#7314`, `PROMTOOL_UNIT_TESTS` in `tests/prometheus/test_k8s_monitoring_alerting.py` runs only 14 of the 22 rule-test pairs in `RULE_GROUP_TESTS`, leaving eight fixtures (`browser_tests.yaml`, `repos_drift_tests.yaml`, `ai_spend_tests.yaml`, `openrouter_reconcile_tests.yaml`, and the four SLO fixture files) unexecuted by `promtool test rules`. In addition, 14 of the 59 active product alerts in `k8s/devops/monitoring/prometheus-rules-values.yaml` have no row in the `## Alerting` table of `k8s/README.md`, and `devops k8s check` does not verify that the table lists every active product alert.

## What Changes

- Extend `PROMTOOL_UNIT_TESTS` in `tests/prometheus/test_k8s_monitoring_alerting.py` to run all 22 pairs in `RULE_GROUP_TESTS`, and fail if any fixture file in `tests/fixtures/prometheus_rules/` contains zero `alert_rule_test` and zero `promql_expr_test` cases (naming the file path).
- Update `tests/fixtures/prometheus_rules/openrouter_reconcile_tests.yaml` so case `"Failed reconciliation Job fires"` expects `namespace: devops` under `exp_labels`.
- Extend `devops k8s check` (`src/devops_cli/k8s/check.py` and `src/devops_cli/commands/k8s/check.py`) to accept optional `--product-dir` and verify that every active product alert in `k8s/devops/monitoring/prometheus-rules-values.yaml` appears in the `## Alerting` table of `k8s/README.md`, reporting any missing alert names and exiting 1.
- Add rows for the 14 missing active product alerts (including `BrowserUnavailable`, `RoadmapServiceItemStuck`, and `RoadmapServiceRoundsFailing`) in `k8s/README.md`.

## Capabilities

### Modified Capabilities

- `k8s-environment-check`: `devops k8s check` additionally checks that every active product alert in `k8s/devops/monitoring/prometheus-rules-values.yaml` has a row in the `## Alerting` table of `k8s/README.md`, raising total check groups from four to five.

## Impact

- Modified source: `src/devops_cli/k8s/check.py`, `src/devops_cli/commands/k8s/check.py`.
- Modified tests & fixtures: `tests/prometheus/test_k8s_monitoring_alerting.py`, `tests/fixtures/prometheus_rules/openrouter_reconcile_tests.yaml`, `tests/commands/k8s/test_k8s_check.py`.
- Modified documentation: `k8s/README.md`, `docs/CLI_REFERENCE.md` (regenerated).

Does this change fit one pull request? Yes, all edits concern Prometheus rule test coverage and Alerting table completeness.

## Feasibility

Verified directly against repository files and `promtool` version 3.16.0:
- `RULE_GROUP_TESTS` has 22 pairs matching all 22 YAML files in `tests/fixtures/prometheus_rules/`, while `PROMTOOL_UNIT_TESTS` currently runs only 14.
- `k8s/devops/monitoring/prometheus-rules-values.yaml` defines 59 active `alert` rules; parsing `k8s/README.md` (`## Alerting` GFM table column `Alert`) shows 14 active alerts missing from the table.
- `tests/fixtures/prometheus_rules/openrouter_reconcile_tests.yaml` currently lists `severity` and `job_name` in `exp_labels` without `namespace: devops`, whereas the alert rule sets `namespace: devops`.

## Existing Tool Considered

Uses the existing `promtool` binary (`promtool test rules`, v3.16.0), `pyyaml`, and `markdown-it-py` already in project dependencies (`pyproject.toml`) to parse rules and GFM tables rather than introducing custom parsers or external scripts.
