## MODIFIED Requirements

### Requirement: Bounded size_bucket and item_class labels
`devops_cli_roadmap_stage_total` SHALL include `size_bucket` (`none`, `s`, `m`, `l`, `xl`) and `item_class` (values in `CONST_BRANCH_TYPES`, defaulting to `chore`), `devops_cli_service_implement_jobs_total` SHALL include `size_bucket` alongside `repo`, `item_class`, and `result`, and `devops_cli_service_implement_failures_total` SHALL keep `class` and `repo` only (#8023).

#### Scenario: Service primes and emits bounded label sets
- **WHEN** `prime_service_counters` initializes the Service metrics for one repository
- **THEN** all `5 * len(CONST_BRANCH_TYPES)` combinations of `size_bucket` and `item_class` exist at zero on `devops_cli_service_implement_jobs_total`, and `devops_cli_service_implement_failures_total` primes `len(FailureClass)` label sets with `class` and `repo` only

### Requirement: Telemetry and workflow documentation
`docs/TELEMETRY.md` SHALL document `size_bucket` and `item_class` for `devops_cli_roadmap_stage_total` and `devops_cli_service_implement_jobs_total`, document `class` and `repo` for `devops_cli_service_implement_failures_total`, and `docs/ROADMAP_WORKFLOW.md` SHALL document `stage.size` in the stage record key table.

#### Scenario: Docs generation stays in sync
- **WHEN** `uv run devops docs generate --check` and `uv run devops docs check` run
- **THEN** both pass without drift
