## MODIFIED Requirements

### Requirement: CronJob manifest joins the devops stack
The devops product base SHALL hold `k8s/devops/cronjob-research-sweep.yaml` (`CronJob` `research-sweep`, schedule `0 */6 * * *`, `concurrencyPolicy: Forbid`, no `suspend: true`), named by `k8s/devops/kustomization.yaml`, so `devops k8s deploy-stack` applies it in the build of the product base before the Helm step.

#### Scenario: Hooks, kustomize, and deploy-stack validate the CronJob
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --files k8s/devops/cronjob-research-sweep.yaml`, `uv run pre-commit run kube-linter --hook-stage manual --files k8s/devops/cronjob-research-sweep.yaml` and `uv run devops kustomize build k8s/devops` run on the branch
- **THEN** both hooks exit 0, and `kustomize build` renders `CronJob` `research-sweep` with schedule `0 */6 * * *` and `concurrencyPolicy: Forbid` without `suspend: true`
