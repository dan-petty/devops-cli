# Proposal: #4809

## Why
The question resolver (`devops roadmap resolve`) must run on a schedule without a person or an agent session (owner requirement of 2026-11-11, `#4780`, approved pipeline split `#5482` Phase 6). No Kubernetes WorkflowTemplate, CronWorkflow, semaphore ConfigMap, or `roadmap.resolve` ConfigMap keys exist in `k8s/devops/` to schedule it.

## What Changes
- Add `k8s/devops/configmap-roadmap-limits.yaml` defining ConfigMap `roadmap-limits` with `steward: "1"`.
- Add `k8s/devops/workflowtemplate-roadmap-resolve.yaml` defining WorkflowTemplate `roadmap-resolve` with `activeDeadlineSeconds: 3600`, mutex `resolve`, semaphore `roadmap-limits/steward`, exit-75 retry limit `3`, ADR 0022 labels, `automountServiceAccountToken: false`, `executor.serviceAccountName: argo-executor`, no GitHub App key (`DEVOPS_CLI_AI_API_KEY` only), and args `["roadmap", "resolve", "--plan", "--limit", "5"]`.
- Add `k8s/devops/cronworkflow-roadmap-resolve.yaml` defining CronWorkflow `roadmap-resolve` on `schedules: ["15 */4 * * *"]` (`UTC`), `concurrencyPolicy: Forbid`, and `startingDeadlineSeconds: 3600`.
- Add `roadmap.resolve.mode: plan`, `roadmap.resolve.repos` matching `service.repos`, and `roadmap.resolve.limit: 5` to `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`, and declare those fields on `RoadmapResolveConfig` (`src/devops_cli/config/settings.py`, `defaults.py`, and generated `docs/ENV_VARS.md` / `docs/CONFIGURATION.md`) so `unknown_setting_keys` accepts them.
- Register the new manifests in `k8s/devops/kustomization.yaml`, `src/devops_cli/commands/k8s/stack_lifecycle.py`, `k8s/README.md`, and `docs/CLUSTER.md`.

## Capabilities

### New Capabilities
- `roadmap-resolve-schedule`: Scheduled Argo Workflows manifests and ConfigMap configuration for `roadmap-resolve`.

### Modified Capabilities
- None.

## Impact
- `k8s/devops/kustomization.yaml`, `k8s/devops/configmap.yaml`, `k8s/devops/configmap-sandbox.yaml`, `k8s/devops/configmap-roadmap-limits.yaml`, `k8s/devops/workflowtemplate-roadmap-resolve.yaml`, `k8s/devops/cronworkflow-roadmap-resolve.yaml`
- `src/devops_cli/commands/k8s/stack_lifecycle.py`, `k8s/README.md`, `docs/CLUSTER.md`
- ConfigMap `devops-cli-config` and `devops-cli-config-sandbox` change in GitOps together (`k8s/devops/`), adding `roadmap.resolve` keys before switching the live schedule past plan mode.

## Feasibility
Verified against `origin/main` before implementation:
- `k8s/devops/workflowtemplate-rag-ingest.yaml`, `k8s/devops/cronworkflow-rag-ingest.yaml`, and `k8s/devops/workflowtemplate-devops-cli-noop.yaml` exist with the Argo Workflows patterns and `kube-linter` / `kustomizeconfig.yaml` fieldSpec.
- `devops roadmap resolve --help` confirms `--plan` and `--limit` options; `RoadmapResolveConfig` in `src/devops_cli/config/settings.py` uses `extra="ignore"`.
- `kube-linter`, `argo`, and `kubectl` binaries are available locally; `devops ci --check --only kube-linter` and `argo lint --offline` validate the manifests.

## Existing Tool Considered
`argoproj/argo-workflows` (in use; see alternatives check on `#4809`): provides CronWorkflow, WorkflowTemplate, retryStrategy, activeDeadlineSeconds, mutex, and semaphore synchronization. Only project-specific manifest settings, ConfigMap keys, ADR 0022 labels, and no-App-token isolation are authored here (estimate: 50,000 tokens and 1.5 hours).
