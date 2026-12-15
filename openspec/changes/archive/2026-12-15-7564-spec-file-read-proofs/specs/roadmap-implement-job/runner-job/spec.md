## MODIFIED Requirements

### Requirement: Implement WorkflowTemplate agent memory
The `agent` container of `WorkflowTemplate` `roadmap-implement` (`k8s/devops/workflowtemplate-roadmap-implement.yaml`) SHALL set a 23Gi memory request and a 23Gi memory limit.

#### Scenario: Implement WorkflowTemplate memory equals 23Gi
- **WHEN** `uv run pre-commit run argo-lint --all-files --hook-stage manual` and `uv run pre-commit run kubeconform --all-files --hook-stage manual` run
- **THEN** the `agent` container sets both `requests.memory` and `limits.memory` to `23Gi`
