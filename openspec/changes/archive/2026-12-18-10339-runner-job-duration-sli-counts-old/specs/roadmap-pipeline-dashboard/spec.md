## ADDED Requirements

### Requirement: Runner Jobs SLI and budget panels read the period record

The panels `Runner Jobs SLI: Jobs that end in time`, `Runner Jobs error budget: left over 28 days` and `Runner Jobs error budget: left over the rolling 28 days` SHALL read the error ratio of the period from `slo:sli_error:ratio_rate4w{sloth_service="runner-jobs", sloth_slo="duration"}`, so an hour with no ended runner Job does not add a good sample to the SLI.

#### Scenario: The period record differs from the 1-hour record

- **WHEN** `uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py` runs the runner Jobs case with `ratio_rate1h` 0.0625, `ratio_rate4w` 0.125 and an error budget of 0.25
- **THEN** the command exits 0, the SLI is 0.875, and the budget left of the tile and of the chart is 0.5
