## ADDED Requirements

### Requirement: A count series on a seconds axis
The linter SHALL report a Prometheus target that reads a `_count` series without the `_sum` of the
same metric as it reports `histogram_count`. A `_count` beside its `_sum` is the divisor of a mean,
and SHALL NOT be reported.

#### Scenario: A mean latency
- **WHEN** a panel with unit `s` divides the rate of `x_seconds_sum` by the rate of `x_seconds_count`
- **THEN** the lint of the dashboard reports no error
