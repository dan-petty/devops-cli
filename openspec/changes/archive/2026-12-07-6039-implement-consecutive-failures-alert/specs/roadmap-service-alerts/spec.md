# Spec Delta

## ADDED Requirements

### Requirement: Three consecutive implement failures of one class warn
`RoadmapServiceImplementConsecutiveFailures` SHALL fire with the severity `warning` and no wait when `devops_cli_service_implement_consecutive_failures{job="roadmap-service"}` is 3 or more for one repository and one failure class. Its expression MUST NOT select or group by `pod` or `instance`.

#### Scenario: A count of 3 fires
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs the promtool case with the gauge at 3 for `repo="example/app"` and `class="plan_defect"`
- **THEN** the alert fires for that repository and class

#### Scenario: A count below 3 and a workstation stay quiet
- **WHEN** the promtool case holds a gauge of 2, a gauge of 0 and a series of `job="devops-cli"` at 5
- **THEN** the alert does not fire for them

#### Scenario: The series moves to a new pod
- **WHEN** the series moves to another `pod` label with the value 3
- **THEN** the alert still fires for the same repository and class
