## Tasks

- [x] 1.1 Add failing regression test `test_outer_ungrouped_aggregation_over_inner_by_guards_on_empty_label_set` in `tests/prometheus/test_k8s_monitoring_alerting.py`.
- [x] 1.2 Add `outer_grouping_labels` to `src/devops_cli/prometheus/promql.py` and use it in `SloSpec.grouping` in `src/devops_cli/prometheus/slo_rules.py`.
- [x] 1.3 Regenerate `k8s/devops/monitoring/prometheus-rules-values.yaml` and confirm zero `promql/impossible` findings from `pint --offline lint`.
- [x] 1.4 Run `pytest tests/prometheus/`, `ruff check`, `mypy`, and `devops openspec archive`.
