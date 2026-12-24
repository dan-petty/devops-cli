## REMOVED Requirements

### Requirement: Agent env sets the package index URL
**Reason**: `uv` treats another index as a change of `uv.lock`: it resolves each package again and writes the address of the index into the lock. The in-cluster index gave no package, so each `uv sync` failed (#11302).
**Migration**: Remove `DEVOPS_CLI_ROADMAP_IMPLEMENT_PYTHON_INDEX_URL` from the deployment. `uv` reads the index that `uv.lock` names.

## ADDED Requirements

### Requirement: Agent env names no package index
The environment of the agent subprocess SHALL name no package index and no insecure index host, so the setup commands of a repository read the index that its lock file names.

#### Scenario: The values of the runner CronJob
- **WHEN** `environment(checkout, home)` runs with the plain values of the `agent` container of `k8s/devops/runner-sizes/base/cronjob-runner.yaml`
- **THEN** the returned environment holds no variable whose name contains `INDEX`, and no `UV_INSECURE_HOST`
