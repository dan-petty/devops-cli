# Tasks: Run OpenSSF Scorecard each week and restrict workflow permissions

- [x] Create `.github/workflows/scorecard.yml` with weekly `schedule`, `workflow_dispatch`, `permissions: {}`, least job permissions, SHA-pinned actions, `publish_results: true`, and SARIF upload.
- [x] Add top-level `permissions: {}` to `.github/workflows/ci.yml`, `.github/workflows/codeql.yml`, `.github/workflows/cleanup-devcontainer.yml`, and `.github/workflows/copilot-setup-steps.yml`.
- [x] Run `uv run devops ci --check --only actionlint,zizmor`, `tests/invariants/test_workflow_contracts.py`, and full `devops ci --check`.
