## ADDED Requirements

### Requirement: Emit one infra_apply result line per apply
Each `devops infra apply` run SHALL log one `RoadmapJob.INFRA_APPLY` result line via `log_job_result` with `applied` for `ApplyResult.OK` or `failed` for `REFUSED`/`STOPPED`, carrying `repo`, `item` (pull request number when run from `roadmap step infra-apply`, else `None`), `playbook`, `hosts`, `changed`, `retries`, and no host name or address (#8500).

#### Scenario: Apply ends ok or stops
- **WHEN** `apply_saved_plan` finishes `ok` or stops/refuses
- **THEN** `log_job_result` receives one `INFRA_APPLY` call with `applied` or `failed`, `playbook`, `hosts`, `changed`, and `retries`
