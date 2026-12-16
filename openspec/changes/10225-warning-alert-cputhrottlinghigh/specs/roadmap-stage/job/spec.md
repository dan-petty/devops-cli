## ADDED Requirements

### Requirement: Stage WorkflowTemplate agent CPU
The `agent` container of `WorkflowTemplate` `roadmap-stage` (`k8s/devops/workflowtemplate-stage.yaml`) SHALL set a 2 CPU request and a 2 CPU limit.

#### Scenario: Stage WorkflowTemplate CPU equals 2
- **WHEN** `uv run pre-commit run argo-lint --all-files --hook-stage manual` and `uv run pre-commit run kubeconform --all-files --hook-stage manual` run
- **THEN** the `agent` container sets both `requests.cpu` and `limits.cpu` to `2`

## MODIFIED Requirements

### Requirement: The stage WorkflowTemplate bounds its agent test workers
The `agent` container of `WorkflowTemplate` `roadmap-stage` SHALL set `PYTEST_XDIST_AUTO_NUM_WORKERS` to the number of its CPU limit so `pytest-xdist` does not start a worker per host CPU.

#### Scenario: A stage agent starts no worker for each CPU of the node
- **WHEN** `uv run pre-commit run argo-lint --all-files --hook-stage manual` and `uv run pre-commit run kubeconform --all-files --hook-stage manual` run
- **THEN** `PYTEST_XDIST_AUTO_NUM_WORKERS` on `agent` is `2`, equal to its CPU limit `2`
