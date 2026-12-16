## ADDED Requirements

### Requirement: Implement WorkflowTemplate agent CPU and test workers
The `agent` container of `WorkflowTemplate` `roadmap-implement` (`k8s/devops/workflowtemplate-roadmap-implement.yaml`) SHALL set a 4 CPU request, a 4 CPU limit, and `PYTEST_XDIST_AUTO_NUM_WORKERS` to `4`.

#### Scenario: Implement WorkflowTemplate CPU and workers equal 4
- **WHEN** `uv run pre-commit run argo-lint --all-files --hook-stage manual` and `uv run pre-commit run kubeconform --all-files --hook-stage manual` run
- **THEN** the `agent` container sets both `requests.cpu` and `limits.cpu` to `4` and `PYTEST_XDIST_AUTO_NUM_WORKERS` to `4`
