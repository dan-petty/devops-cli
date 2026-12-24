## REMOVED Requirements

### Requirement: Stage WorkflowTemplate agent memory
**Reason**: A pod of 21Gi and an implement pod need 44.6 GiB together, which the largest node almost never has free. The peaks that gave this size no longer occur (#9223).
**Migration**: The requirement "The stage agent asks for 12Gi of memory" replaces it.

## ADDED Requirements

### Requirement: The stage agent asks for 12Gi of memory
The `agent` container of `WorkflowTemplate` `roadmap-stage` (`k8s/devops/workflowtemplate-stage.yaml`) SHALL set a 12Gi memory request and a 12Gi memory limit, keeping the limit equal to the request. The size is the highest peak since the bound of the test workers, 7.85 GiB, plus 50 %, rounded up to a whole GiB.

#### Scenario: Stage WorkflowTemplate memory equals 12Gi
- **WHEN** `uv run pre-commit run argo-lint --all-files --hook-stage manual` and `uv run pre-commit run kubeconform --all-files --hook-stage manual` run
- **THEN** the `agent` container sets both `requests.memory` and `limits.memory` to `12Gi`
