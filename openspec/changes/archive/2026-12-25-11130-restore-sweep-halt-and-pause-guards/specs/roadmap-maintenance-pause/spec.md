# roadmap-maintenance-pause Delta

## ADDED Requirements

### Requirement: The pause does not stop the sweep and the metrics
The maintenance pause SHALL stop the creation of units in the scheduled sweep and SHALL NOT stop its rows, so a sweep reads the end of a unit and enforces its deadline also during the pause (#7454). The review launcher SHALL create no Job and record no start while `is_service_poll_paused()` is true. `WorkflowTemplate/roadmap-metrics` SHALL pass no `--skip-if-paused`, because the metrics create no unit.

#### Scenario: A row that starts a review Job
- **WHEN** a pull request is due for a review, and the row `watch` runs in a scheduled sweep during the pause
- **THEN** the launcher creates 0 Jobs, and the row does not fail

#### Scenario: The metrics template
- **WHEN** an agent runs `git grep -c -e '--skip-if-paused' -- k8s/devops/workflowtemplate-roadmap-metrics.yaml`
- **THEN** the command prints no count, and `uv run pre-commit run argo-lint --hook-stage manual --all-files` exits 0
