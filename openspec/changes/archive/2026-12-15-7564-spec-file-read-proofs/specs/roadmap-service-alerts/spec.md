## MODIFIED Requirements

### Requirement: Each alert points to its runbook step

Each description in the group SHALL end with `(docs/CLUSTER.md, Roadmap service)`, and that section SHALL say what to do for each alert.

#### Scenario: The README section

- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** each description points to the section, and the section names each alert

### Requirement: The webhook route has its own alert group
The rule group `roadmap-service-webhooks` in `k8s/devops/monitoring/prometheus-rules-values.yaml`, separate from the group `roadmap-service`, SHALL hold the warning alert `RoadmapServiceWebhooksRejected`. Its description SHALL end with `(docs/CLUSTER.md, Roadmap service)`, and that section SHALL name the alert.

#### Scenario: The rule names the Service
- **WHEN** `promtool check rules` validates `k8s/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** each selector of `devops_cli_service_webhook_deliveries_total` has `job="roadmap-service"` and `outcome="rejected"`

#### Scenario: The README section
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** the description points to the section, and the section names the alert

### Requirement: The planner tools have their own alert group
The rule group `roadmap-service-tools` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL hold the warning alerts `RoadmapServiceToolUnused` and `RoadmapToolErrorsRise`. The selectors of `RoadmapServiceToolUnused` SHALL match the jobs `roadmap-service`, `roadmap-stage`, `roadmap-implement` and `roadmap-fix-checks`. Its description SHALL end with `(docs/CLUSTER.md, Roadmap service)`, and that section SHALL name the alert.

#### Scenario: The selectors of the group
- **WHEN** `promtool check rules` validates `k8s/devops/monitoring/prometheus-rules-values.yaml`
- **THEN** each selector of `RoadmapServiceToolUnused` matches the four jobs

#### Scenario: The README section
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** the description points to the section, and the section names the alert
