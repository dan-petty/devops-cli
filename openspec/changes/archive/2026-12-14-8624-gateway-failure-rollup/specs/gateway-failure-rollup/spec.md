## ADDED Requirements

### Requirement: Daily gateway failure rollup and store kind
The store SHALL register content kind `gateway-failures` for bucket `reports-private` and prefix `gateway-failures/`. The `devops ai gateway rollup` command SHALL query `litellm_deployment_failure_responses_total` for one UTC day grouped by `--model-label` (default `model_group`) and `--error-label` (default `exception_class`), write one JSON object at `gateway-failures/dt=<day>/rows.json` with content type `application/json`, and fail without writing when total failures are positive and the split returns no series. `docs/runbooks/gateway-rollup.md` SHALL record `schedule=15 1 * * *` and `store=s3://reports-private/gateway-failures/`.

#### Scenario: Fixture day writes four rows to reports-private
- **WHEN** `devops ai gateway rollup` runs for `2026-10-24` against recorded Prometheus answers with two model groups and two error classes
- **THEN** the command writes one `application/json` object at `reports-private/gateway-failures/dt=2026-10-24/rows.json` holding four rows with `day`, `model_group`, `error_class`, and `n`

#### Scenario: Positive total failures with empty split stops without writing
- **WHEN** `devops ai gateway rollup` runs for a day with total failures greater than zero and no split series
- **THEN** the command exits non-zero, names `--model-label` and `--error-label`, and issues no PutObject call
