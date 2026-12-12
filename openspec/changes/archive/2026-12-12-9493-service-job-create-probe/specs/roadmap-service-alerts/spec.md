## ADDED Requirements

### Requirement: A refused Job create has a critical alert
The rule group `roadmap-service` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL hold the critical alert `RoadmapServiceJobCreateRefused` with the expression `max by (row, repo) (devops_cli_service_job_create_refused{job="roadmap-service"}) > 0`, `for: 0m`, and a description that tells to read the message in the Service log and to compare the Job with the policy.

#### Scenario: promtool reads the rule
- **WHEN** `promtool check rules` runs over the alert rules of the values file
- **THEN** it accepts the rule `RoadmapServiceJobCreateRefused`, and the series of its expression is one that the Service sends
