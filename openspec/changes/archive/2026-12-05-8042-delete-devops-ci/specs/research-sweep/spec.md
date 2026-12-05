## MODIFIED Requirements

### Requirement: CronJob manifest joins the devops stack
The devops product base SHALL hold `k8s/devops/cronjob-research-sweep.yaml` (`CronJob` `research-sweep`, schedule `0 */6 * * *`, `concurrencyPolicy: Forbid`, no `suspend: true`), listed in `k8s/devops/kustomization.yaml` and `PRODUCT_MANIFESTS_BY_STACK["devops"]` (`src/devops_cli/commands/k8s/stack_lifecycle.py`).

#### Scenario: Hooks, kustomize, and deploy-stack validate the CronJob
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --files k8s/devops/cronjob-research-sweep.yaml`, `uv run pre-commit run kube-linter --hook-stage manual --files k8s/devops/cronjob-research-sweep.yaml`, `uv run devops kustomize build k8s/devops`, and `uv run devops k8s deploy-stack --stack devops --dry-run` run on the branch
- **THEN** both hooks exit 0, `kustomize build` renders `CronJob` `research-sweep` with schedule `0 */6 * * *` and `concurrencyPolicy: Forbid` without `suspend: true`, and `deploy-stack --dry-run` lists `cronjob-research-sweep.yaml`
