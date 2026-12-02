## ADDED Requirements

### Requirement: Copilot setup workflow covers every setup input
The `push.paths` and `pull_request.paths` triggers of `.github/workflows/copilot-setup-steps.yml` SHALL list `.github/workflows/copilot-setup-steps.yml`, `.github/actions/devtools-commands/**`, `.devcontainer/Dockerfile`, `.github/actions/setup-toolchain/**`, `uv.lock`, `pyproject.toml`, `.node-version`, `package.json`, `package-lock.json`, and `.pre-commit-config.yaml`, with a comment directly above each path naming the step that reads it and why a change starts a run.

#### Scenario: Workflow checks verify every setup input
- **WHEN** `uv run devops ci --check --only actionlint,zizmor,docs` runs on the workflow
- **THEN** all checks pass on `.github/workflows/copilot-setup-steps.yml`
