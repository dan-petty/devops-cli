## MODIFIED Requirements

### Requirement: Resolve objects in the render
The kustomize render of `k8s/devops` SHALL hold a WorkflowTemplate and a CronWorkflow named `roadmap-resolve`.

#### Scenario: Render holds the resolve objects
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs
- **THEN** the kube-linter hook exits 0 and reports no finding for the rendered `roadmap-resolve` objects
