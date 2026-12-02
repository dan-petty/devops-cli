## ADDED Requirements

### Requirement: Static Analysis installs kpt for the k8s row
The `Static Analysis` job of the CI workflow SHALL install the kpt release binary at the pinned version before its quality gate step runs.

#### Scenario: The Static Analysis job holds kpt
- **WHEN** The command `uv run devops ci --check --only actionlint,zizmor` runs on the change to the CI workflow
- **THEN** The command passes, and the `Static Analysis` job installs `kpt` on `PATH` before the `Static Analysis Quality Gate` step
