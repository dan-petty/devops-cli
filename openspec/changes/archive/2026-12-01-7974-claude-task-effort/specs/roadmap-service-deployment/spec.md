## ADDED Requirements

### Requirement: The Claude tasks of the Service template run at high effort
The ConfigMap template `k8s/devops/configmap.yaml` SHALL set `reasoning_effort: high` on the tasks `stage`, `stage_review`, `fix_plan`, `fix_plan_review`, `implement` and `implement_split`.

#### Scenario: The template is read
- **WHEN** the template is validated as settings
- **THEN** each of the six tasks holds the effort `high`
