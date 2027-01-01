# Spec Delta

## MODIFIED Requirements

### Requirement: Publish token omits workflows write for a plan with no workflow file
The `publish` phase SHALL NOT request `workflows: write` when the merged plan names no workflow file. The plan names its workflow files with `plan_workflows` of `src/devops_cli/roadmap/phases/publish.py`, so the requirement "Workflow files of a plan follow the Changes line" of `roadmap-implement-job/selection` decides it.

#### Scenario: Publish token for a plan with no workflow file
- **WHEN** the test builds the token request of `publish` for a merged plan that names no file under `.github/workflows/`
- **THEN** the requested permissions hold no `workflows` key, and `contents` and `pull_requests` stay `write`

### Requirement: Publish token asks workflows write for a workflow file
The `publish` phase MUST request `workflows: write` when the merged plan names a workflow file. The plan names its workflow files with `plan_workflows` of `src/devops_cli/roadmap/phases/publish.py`, so the requirement "Workflow files of a plan follow the Changes line" of `roadmap-implement-job/selection` decides it.

#### Scenario: Publish token for a plan with a workflow file
- **WHEN** the test builds the token request of `publish` for a merged plan that names `.github/workflows/ci.yml`
- **THEN** the requested permissions hold `workflows: write`
