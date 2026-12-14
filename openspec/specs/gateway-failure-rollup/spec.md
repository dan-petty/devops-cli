# gateway-failure-rollup Specification

## Purpose

Record daily LiteLLM gateway deployment failure counts split by model group and error class in the private object store so postmortems retain historical breakdowns past Prometheus and Loki retention windows.

## Requirements

### Requirement: Store kind for daily gateway failures
The store SHALL register content kind `gateway-failures` for bucket `reports-private` and prefix `gateway-failures/`.

#### Scenario: Listing seeded daily objects
- **WHEN** `reports-private/gateway-failures/dt=2026-10-24/rows.json` is seeded in the store
- **THEN** listing content kind `gateway-failures` returns a key ending with `dt=2026-10-24/rows.json`

### Requirement: Daily gateway failure rollup command
`devops ai gateway rollup` SHALL query `litellm_deployment_failure_responses_total` for one UTC day grouped by `--model-label` (default `model_group`) and `--error-label` (default `exception_class`), and write one `application/json` object at `gateway-failures/dt=<day>/rows.json`.

#### Scenario: Fixture day writes four rows to reports-private
- **WHEN** `devops ai gateway rollup` runs for `2026-10-24` against recorded Prometheus answers with two model groups and two error classes
- **THEN** the command writes one `application/json` object at `reports-private/gateway-failures/dt=2026-10-24/rows.json` holding four rows with `day`, `model_group`, `error_class`, and `n`

### Requirement: Empty split guard and runbook
When total failures for the day are positive and the split query returns no series, `devops ai gateway rollup` MUST exit non-zero, name `--model-label` and `--error-label`, and issue no store write. `docs/runbooks/gateway-rollup.md` MUST record `schedule=15 1 * * *` and `store=s3://reports-private/gateway-failures/`.

#### Scenario: Positive total failures with empty split stops without writing
- **WHEN** `devops ai gateway rollup` runs for a day with total failures greater than zero and no split series
- **THEN** the command exits non-zero, names `--model-label` and `--error-label`, and issues no PutObject call
