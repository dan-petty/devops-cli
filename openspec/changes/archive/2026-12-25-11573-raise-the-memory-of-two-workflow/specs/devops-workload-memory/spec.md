## ADDED Requirements

### Requirement: Two Workflow steps hold the size of the memory rule
The step `due-review` of WorkflowTemplate `project-review` SHALL request `1193Mi` and be limited to `1193Mi`. The step `metrics` of WorkflowTemplate `roadmap-metrics` SHALL request `1150Mi` and be limited to `1150Mi`. Each size is 1.25 times the 7-day maximum of 2026-12-25.

#### Scenario: The sizes in the templates
- **WHEN** a test reads `k8s/devops/workflowtemplate-project-review.yaml` and `k8s/devops/workflowtemplate-roadmap-metrics.yaml`
- **THEN** request and limit of `due-review` are `1193Mi`, and request and limit of `metrics` are `1150Mi`.

### Requirement: Pending an agent after the release of the two sizes
7 days after the release, the 7-day maximum of `due-review` and of `metrics` SHALL be below 85 % of the new limit.

#### Scenario: Live check of the maximum after 7 days
- **WHEN** Earliest start: 7 days after the Argo CD sync of the release; latest start: 30 days after it. An agent runs `uv run devops prometheus query 'max by (pod) (max_over_time(container_memory_working_set_bytes{namespace="devops",container="main",pod=~"project-review-.*|roadmap-metrics-.*"}[7d]))'`.
- **THEN** each value for `due-review` is below 1014 MiB, and each value for `metrics` is below 977 MiB.
