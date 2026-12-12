## MODIFIED Requirements

### Requirement: The grades and the counter read the stage Jobs
The job grade report and the panels of the job grades SHALL read the result lines of the Service, of the stage Job pods, and of the `prepare` and `publish` containers of a docs-audit runner Job. They SHALL read no other container of a runner pod, such as `agent` of a phased Job or `runner` of a one-container runner pod, and no other pod that runs a coding agent. The Service SHALL count each stage Job in `devops_cli_service_stage_jobs_total` by `repo`, `result` and `class`.

#### Scenario: The selector of the grades
- **WHEN** the report plans its queries
- **THEN** each query selects the containers `service`, `stage`, `prepare` and `publish` of the namespace `devops`
