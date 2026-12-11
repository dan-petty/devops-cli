## ADDED Requirements

### Requirement: Event guard matches outer aggregation grouping labels
`SloSpec.grouping` SHALL derive its labels from the outermost aggregation of `total_query`, returning an empty label set when the outer aggregation has no `by (...)` clause so `_event_guard` emits `and on ()`.

#### Scenario: Outer ungrouped aggregation over inner by clause
- **WHEN** `total_query` wraps an inner `max by (job_name) (...)` inside an ungrouped `count(...)`
- **THEN** `SloSpec.grouping` is empty, the generated `RunnerJobsDuration*` alerts emit `and on ()`, and `pint --offline lint k8s/devops/monitoring/prometheus-rules-values.yaml` reports zero `promql/impossible` findings
