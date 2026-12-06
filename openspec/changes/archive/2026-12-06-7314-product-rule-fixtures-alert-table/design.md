# Design

## Decisions

1. **Alias `PROMTOOL_UNIT_TESTS = RULE_GROUP_TESTS`**: All 22 entries in `RULE_GROUP_TESTS` correspond to the 22 YAML fixture files in `tests/fixtures/prometheus_rules/`. Running `RULE_GROUP_TESTS` directly prevents future non-service groups from being omitted.
2. **Explicit empty-fixture guard in Python**: Parse each YAML fixture under `tests/fixtures/prometheus_rules/` with `yaml.safe_load` and fail naming the file path when no `tests` entry has a non-empty `alert_rule_test` or `promql_expr_test` list, tested against both a synthetic empty file and all repository fixtures.
3. **Alerting table completeness inside `check_environment_tree`**: Add `check_alerting_table(product_root, *, root=None)` in `src/devops_cli/k8s/check.py` (invoked by `check_environment_tree` and configurable via `--product-dir` on `devops k8s check`). It reads `prometheus-rules-values.yaml` (`serverFiles`), collects all rule dicts containing key `alert`, parses column 0 (`Alert`) of the `## Alerting` GFM table in `k8s/README.md` with `markdown-it-py`, and reports missing alert names in a finding line. When no explicit `product_root` is passed and `<resolve_product_root()>/monitoring/prometheus-rules-values.yaml` is absent (for example, running against an external infra repo checkout), it falls back to the repository checkout adjacent to `src/devops_cli` if present.
4. **Add all 14 missing alert rows to `k8s/README.md`**: Document each missing active alert (`14` rows total, restoring `59/59` active alert coverage in column `Alert`) concisely in ASD-STE100 matching its rule expression and `description` annotation, ending each row cleanly with `|` after the `Do this` cell so the existing GFM cell-rendering test continues to pass.

## Rejected alternatives

- **Rely on `promtool test rules` alone to catch empty fixtures**: Rejected because `promtool test rules` (v3.16.0) exits 0 when a rule-test file has an empty or case-less `tests` list.
- **Document only `BrowserUnavailable` and `RoadmapServiceItemStuck` without a check in `devops k8s check`**: Rejected because `k8s/devops/monitoring/prometheus-rules-values.yaml` already drifted by 14 alerts (`59` active vs `45` documented in column `Alert`) with no automated check catching omissions.
- **Create a separate CLI command or standalone script**: Rejected because `devops k8s check` (`src/devops_cli/commands/k8s/check.py`) already aggregates product-coupled Kubernetes and monitoring checks. No gate of this repository runs it, so `tests/prometheus/test_k8s_monitoring_alerting.py` calls `check_alerting_table` on the real files.
