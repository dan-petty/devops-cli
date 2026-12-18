## MODIFIED Requirements

### Requirement: Resolve template bounds, synchronizes, retries, and runs three phases
The `roadmap-resolve` WorkflowTemplate SHALL set `activeDeadlineSeconds: 3600`, mutex `resolve`, semaphore `roadmap-limits/steward`, and `retryStrategy` (`limit: "3"`, exit code 75, read from `lastRetry.exitCode` or, for the init container `prepare`, from `lastRetry.message`). It SHALL pass no `--plan` or `--limit` flag and SHALL run `prepare`, `agent`, and `publish` phases in order over an `emptyDir` (#7280, #8885, #10603).

#### Scenario: Template synchronization, phases, and retry validate
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files`, `uv run pre-commit run kubeconform --hook-stage manual --all-files`, and `uv run pre-commit run argo-lint --hook-stage manual --all-files` run
- **THEN** each command exits 0 and reports no error for `k8s/devops/workflowtemplate-roadmap-resolve.yaml`
