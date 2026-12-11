## Why

`pint --offline lint k8s/devops/monitoring/prometheus-rules-values.yaml` reports `promql/impossible` on the four generated `RunnerJobsDuration*` SLO burn-rate alerts (`RunnerJobsDurationPage1h`, `RunnerJobsDurationPage6h`, `RunnerJobsDurationTicket1d`, `RunnerJobsDurationTicket3d`). `SloSpec.grouping` scanned for any `by (...)` inside `total_query` and matched the inner `max by (job_name)` even though the outer `count(...)` aggregation produces an unlabelled vector, so `_event_guard` emitted `and on (job_name)` instead of `and on ()`.

## What Changes

- Add `outer_grouping_labels` in `src/devops_cli/prometheus/promql.py` to return only the grouping labels kept by the outermost aggregation of a PromQL expression (returning an empty `frozenset` when the outer aggregation has no `by (...)` clause).
- Update `SloSpec.grouping` in `src/devops_cli/prometheus/slo_rules.py` to derive grouping labels from `outer_grouping_labels(self.total_query)`.
- Regenerate `k8s/devops/monitoring/prometheus-rules-values.yaml` so all four `RunnerJobsDuration*` burn-rate alerts emit `and on ()`.
- Add a unit test in `tests/prometheus/test_k8s_monitoring_alerting.py` covering outer ungrouped aggregation over an inner `by (...)` clause.

## Capabilities

### Modified Capabilities

- `product-monitoring-content`: Add requirement that SLO burn-rate event guards match only the grouping labels of the outer aggregation of `total_query`, emitting `and on ()` when the outer aggregation produces an unlabelled vector.

## Impact

- `src/devops_cli/prometheus/promql.py`
- `src/devops_cli/prometheus/slo_rules.py`
- `k8s/devops/monitoring/prometheus-rules-values.yaml`
- `tests/prometheus/test_k8s_monitoring_alerting.py`

## Premise Check

Verified locally before implementation:
- `pint --offline lint k8s/devops/monitoring/prometheus-rules-values.yaml` reported `promql/impossible` on all four `RunnerJobsDuration*` alert rules because `and on (job_name)` followed an unlabelled `count(max by (job_name) (...))`.
- The new test `test_outer_ungrouped_aggregation_over_inner_by_guards_on_empty_label_set` failed before the fix (`frozenset({'job_name'}) != frozenset()`) and passed after the fix.

## Existing Tool Considered

Uses the existing `promql.py` parser helpers and `pint --offline lint` (`https://github.com/cloudflare/pint`, Apache-2.0) to verify the generated rules. No new tool or dependency is added.
