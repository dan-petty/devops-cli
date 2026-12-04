## MODIFIED Requirements

### Requirement: The stage row runs on the status lane and plans no item
The row `stage` SHALL run on the status lane. It SHALL call no model, plan no item and read no model clone: a stage Job plans each item.

#### Scenario: The row makes no model call
- **WHEN** the row runs a round with a Ready item
- **THEN** it reads no model and no model clone, and it creates one stage Job with no owner reference

### Requirement: The grades and the counter read the stage Jobs
The job grade report and the panels of the job grades SHALL read the result lines of the Service, and of the stage Job pods, and no runner pod. The Service SHALL count each stage Job in `devops_cli_service_stage_jobs_total` by `repo`, `result` and `class`.

#### Scenario: The selector of the grades
- **WHEN** the report plans its queries
- **THEN** each query selects the containers `service`, `stage`, `prepare` and `publish` of the namespace `devops`
