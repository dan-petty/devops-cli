## ADDED Requirements

### Requirement: The latency panel shows seconds for a histogram of another unit
`ServiceSpec` SHALL take the field `latency_unit` with the values `s` (default), `ms` and `us`, the unit of the buckets of `latency`. Each latency query SHALL divide its quantile into seconds, and the latency panel SHALL keep the unit `s`.

#### Scenario: A histogram of microseconds
- **WHEN** `uv run pytest -n 4 tests/grafana/test_service_dashboard.py -k histogram_of_another_unit` builds a spec with `latency_unit = "us"`
- **THEN** each latency query divides its quantile by 1000000 and the panel has the unit `s`
