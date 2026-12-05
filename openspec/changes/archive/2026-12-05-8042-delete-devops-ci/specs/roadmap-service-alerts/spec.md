## MODIFIED Requirements

### Requirement: An issue with two branches fires an alert
The rule group `roadmap-service-items` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL hold the warning alert `RoadmapIssueTwoBranches`. It SHALL fire when `devops_cli_roadmap_issue_branches` of the job `roadmap-service` is above 1 for 1 hour, with the labels `repo` and `issue`.

#### Scenario: Promtool rule test
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs the promtool rule test with 2 branches of one issue for 1 hour and 1 branch of another issue
- **THEN** the check passes, the alert fires for the first issue after 1 hour and not before, and it stays quiet for the second
