# Spec Delta

## MODIFIED Requirements

### Requirement: The stage WorkflowTemplate is the template of a stage unit
The manifests SHALL hold `WorkflowTemplate` `roadmap-stage` in namespace `devops` (`k8s/devops/workflowtemplate-stage.yaml`). Its init container `prepare` and its `containerSet` containers `agent` and `main` (`--phase publish`) run `ghcr.io/dan-petty/devops-cli/runner` with `main` depending on `agent`, ServiceAccount `devops-cli`, executor `argo-executor`, mutex `item-{{workflow.parameters.lock}}-shard-<k>` (k = item mod 16), semaphore `agent`, and `retryStrategy` on exit code 75.

#### Scenario: Validate the stage WorkflowTemplate
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run pre-commit run argo-lint --hook-stage manual --all-files` run on the changed `k8s/devops/workflowtemplate-stage.yaml`
- **THEN** both commands exit 0 and validate the template with the init container `prepare` and the `containerSet`, with `main` depending on `agent`

#### Scenario: The rendered WorkflowTemplate
- **WHEN** `kustomize`, `argo-lint`, `kubeconform`, and `kube-linter` render and validate `k8s/devops`
- **THEN** `WorkflowTemplate` `roadmap-stage` passes all checks, keeps the App key and cache/state passwords in `prepare` and `main` (`--phase publish`) only, keeps the model key in `agent` only, binds `--repo` and `DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY` to `{{workflow.parameters.repo}}`, sets `DEVOPS_CLI_ROADMAP_STATE_USER=sweep` on `prepare` and `main` (`--phase publish`) only, and sets `PYTEST_XDIST_AUTO_NUM_WORKERS` on `agent` to its CPU limit

#### Scenario: The digest of the runner image
- **WHEN** `kubectl kustomize` renders a kustomization over `k8s/devops` with an image override for `ghcr.io/dan-petty/devops-cli/runner`
- **THEN** each container of `WorkflowTemplate` `roadmap-stage` names that tag and digest
