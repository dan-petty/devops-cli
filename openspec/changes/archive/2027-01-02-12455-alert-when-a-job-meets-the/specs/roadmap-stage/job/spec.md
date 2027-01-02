## MODIFIED Requirements

### Requirement: The grades and the counter read the stage Jobs
The job grade report and the panels of the job grades SHALL read the result lines of the Service and of containers `stage`, `prepare` and `publish` of the Job pods, and SHALL NOT read `agent` of a phased Job, `runner` of a one-container runner pod, or another pod that runs a coding agent. The Service SHALL count in `devops_cli_service_stage_jobs_total` by `repo`, `result` and `class` only each stage Job that the stage row creates or finds by 409, and each stage Job that ended with no check-in.

#### Scenario: The selector of the grades
- **WHEN** the report plans its queries
- **THEN** each query selects the containers `service`, `stage`, `prepare` and `publish` of the namespace `devops`

#### Scenario: The runner Jobs that write a result line
- **WHEN** the runner Jobs of the namespace `devops` run
- **THEN** of the runner Jobs, the docs-audit Job writes a result line from `prepare` and `publish`, and the infra-apply Job writes its `infra_apply` line from `publish`
