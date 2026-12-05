# Proposal: #4821

## Why
The `split` roadmap row (`devops roadmap split`) has no scheduled Argo Workflows CronWorkflow or WorkflowTemplate in `k8s/devops/`.

## What Changes
- Add `k8s/devops/workflowtemplate-roadmap-split.yaml` running `devops roadmap split --plan --limit 2` with mutex `split`, semaphore `roadmap-limits/steward`, `activeDeadlineSeconds: 3000`, `podGC.strategy: OnWorkflowSuccess`, `ttlStrategy.secondsAfterCompletion: 3600`, exit-75 retry, `automountServiceAccountToken: false`, `executor.serviceAccountName: argo-executor`, `devops-cli-config` mounted at `/config`, ADR 0022 labels, and only `DEVOPS_CLI_AI_API_KEY` and `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` secret keys.
- Add `k8s/devops/cronworkflow-roadmap-split.yaml` running on `schedules: ["30 */6 * * *"]` (`timezone: UTC`, `concurrencyPolicy: Forbid`).
- Include both manifests in `k8s/devops/kustomization.yaml`, `PRODUCT_POST_HELM_BY_STACK["devops"]` (`src/devops_cli/commands/k8s/stack_lifecycle.py`), `k8s/README.md`, and `docs/CLUSTER.md`.
- Add kustomize render, secret-key, ADR 0022 label, and `deploy-stack` assertions in `tests/commands/k8s/test_k8s_devops_stack.py`.

## Capabilities
- `roadmap-split-schedule`: Scheduled Argo Workflows `CronWorkflow` and `WorkflowTemplate` `roadmap-split` in `k8s/devops`.

## Impact
- `k8s/devops/workflowtemplate-roadmap-split.yaml`, `k8s/devops/cronworkflow-roadmap-split.yaml`, `k8s/devops/kustomization.yaml`
- `src/devops_cli/commands/k8s/stack_lifecycle.py`
- `k8s/README.md`, `docs/CLUSTER.md`
- `tests/commands/k8s/test_k8s_devops_stack.py`

## Feasibility
- Confirmed on `origin/main` that `devops roadmap split --plan --limit 2` is registered (`src/devops_cli/commands/roadmap_jobs.py:408`), `ConfigMap roadmap-limits` defines `steward: "1"`, `cronjob-runner.yaml` uses `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, and `kubectl apply --dry-run=server` works against `homelab-k3s`.

## Existing Tool Considered
- Argo Workflows (`argoproj/argo-workflows`, Apache-2.0, in use): provides CronWorkflow scheduling, semaphore/mutex synchronization, deadlines, and exit-code retry without custom orchestration code.
