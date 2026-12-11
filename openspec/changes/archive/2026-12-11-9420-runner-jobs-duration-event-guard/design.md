## Context

`SloSpec.grouping` in `src/devops_cli/prometheus/slo_rules.py` previously called `grouping_labels(self.total_query)`, which collects every `by (...)` clause at any nesting depth. For `slo-runner-jobs-duration.yaml`, `total_query` is `count(max by (job_name) (last_over_time(...)) > 0)`: the inner `max by (job_name)` collapses duplicate series per Job, and the outer `count(...)` removes all labels. Emitting `and on (job_name)` therefore produced an impossible vector match flagged by `pint`.

## Decisions

- Keep `grouping_labels()` unchanged for callers that inspect all `by (...)` clauses in an expression.
- Add `outer_grouping_labels(expr)` in `src/devops_cli/prometheus/promql.py` that strips outer parentheses, parses the outermost aggregation operator (with optional `by (...)` before or after the argument list), and returns its `by (...)` labels — or `frozenset()` when the outermost aggregation has no `by (...)` clause. For non-aggregation outer expressions, fall back to `grouping_labels(expr)`.
- Switch `SloSpec.grouping` to `outer_grouping_labels(self.total_query)` and regenerate `k8s/devops/monitoring/prometheus-rules-values.yaml`.
