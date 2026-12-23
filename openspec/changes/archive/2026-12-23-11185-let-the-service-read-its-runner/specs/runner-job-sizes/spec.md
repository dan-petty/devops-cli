## ADDED Requirements

### Requirement: Each runner template runs its phases in order
Each rendered CronJob template under `k8s/devops/runner-sizes/` SHALL hold the init containers `prepare` and `agent` in this order and the container `publish`.

#### Scenario: A size patch keeps the order
- **WHEN** `kubectl kustomize` renders `docs-audit`, `fix-conflict` and `infra-plan` of `k8s/devops/runner-sizes/`
- **THEN** the first init container is `prepare`, the second is `agent`, and the API server admits the Job that `runner_job` builds from the render
