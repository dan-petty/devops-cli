## MODIFIED Requirements

### Requirement: Stage WorkflowTemplate agent memory
The `agent` container of `WorkflowTemplate` `roadmap-stage` (`k8s/devops/workflowtemplate-stage.yaml`) SHALL set a 21Gi memory request and a 21Gi memory limit, keeping the limit equal to the request.

#### Scenario: Stage WorkflowTemplate memory equals 21Gi
- **WHEN** `uv run pre-commit run argo-lint --all-files --hook-stage manual` and `uv run pre-commit run kubeconform --all-files --hook-stage manual` run
- **THEN** the `agent` container sets both `requests.memory` and `limits.memory` to `21Gi`
