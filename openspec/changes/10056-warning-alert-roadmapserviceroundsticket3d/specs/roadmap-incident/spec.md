# Spec Delta

## MODIFIED Requirements

### Requirement: Allowed alert labels
`ALLOWED_ALERT_LABELS` SHALL include `ci_workflow`, `ci_job`, and `ci_branch`, and `repo`, `row`, `sloth_service`, `sloth_slo` and `sloth_severity`, and public incident bodies SHALL omit alert labels outside `ALLOWED_ALERT_LABELS`.

#### Scenario: Public text
- **WHEN** `run_incident_job` files an issue for a `CIJobTimeOverBudget` alert with `ci_workflow`, `ci_job`, `ci_branch`, and an extra unlisted label
- **THEN** the issue body includes `ci_workflow`, `ci_job`, and `ci_branch`, excludes the extra label, and the title holds the job name

#### Scenario: A rounds SLO warning alert files one ticket that names the repository and the row
- **WHEN** `uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py -k rounds_slo_warning_ticket` runs `run_incident_job` with one unsilenced `RoadmapServiceRounds` alert that holds `severity: warning`, `sloth_id`, `sloth_service`, `sloth_slo`, `sloth_severity: ticket`, `repo` and `row`, an active duration of 249 minutes, and a `summary` annotation that names the repository and the row
- **THEN** one issue with the labels `type/bug`, `scope/monitoring`, `status/new` and `priority/p2-medium` is created, the summary line of its body holds that annotation and so names the repository and the row, and its body holds `repo`, `row`, `sloth_service`, `sloth_slo` and `sloth_severity` in its Labels line
