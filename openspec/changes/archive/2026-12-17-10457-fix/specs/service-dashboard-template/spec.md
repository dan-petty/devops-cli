## ADDED Requirements

### Requirement: A table can show the mean latency
`ServiceSpec` SHALL take the boolean field `latency_mean`, `false` by default. With `true`, the
latency panel SHALL show the mean, the rate of the `_sum` over the rate of the `_count` of the
histogram that `latency` names. A `latency` that names no `_bucket` series SHALL then be refused.

#### Scenario: A sparse histogram
- **WHEN** a spec sets `latency_mean` with a histogram in microseconds
- **THEN** the latency panel has one query, the sum over the count in seconds
