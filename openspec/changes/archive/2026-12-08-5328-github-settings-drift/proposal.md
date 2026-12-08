# Proposal: #5328

## Why

A change to a GitHub setting made outside OpenTofu, or a setting that drops from state, stays invisible until someone runs a manual plan. CronJob `repos-drift` checks repository settings against the template baseline each night, but it reads no OpenTofu root and no Kubernetes state Secret.

## What Changes

- Add optional `repo` (`owner/name`) on `TFStackConfig` entries of `tf.stacks`, and serialize Pydantic models properly in `devops config get <key> --json`.
- Update `prepare_tf_stack_run` and `tf_child_env` (and invoke `_prepare_tf_stack_run` in `devops tf drift`) so that when `service.github_app.drift_check` is `true`, `tofu` receives the Service App installation token minted with `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` as `GITHUB_TOKEN`.
- Add `k8s/devops/workflowtemplate-github-settings-drift.yaml` and `k8s/devops/cronworkflow-github-settings-drift.yaml`, and register them in `k8s/devops/kustomization.yaml`. The Workflow resolves `tf.stacks` entries having `repo` and a `tf/github/` path, checks out each repository in parallel as ServiceAccount `github-settings-drift` (`automountServiceAccountToken: true`, `KUBE_IN_CLUSTER_CONFIG=true`, `DEVOPS_CLI_SERVICE_GITHUB_APP_DRIFT_CHECK=true`), runs `devops tf init`, `devops tf drift`, and `devops tf plan -detailed-exitcode -lock=false` under nested timeouts, and fails on exit 2 or error.
- Add `GitHubSettingsDriftFailed` in `k8s/devops/monitoring/prometheus-rules-values.yaml` with `promtool` unit test cases in `tests/fixtures/prometheus_rules/argo_workflows_tests.yaml`.
- Update `k8s/README.md` and regenerate configuration docs.

## Capabilities

- `tf-github-agent-guard` (modified): `tf.stacks[].repo` optional field and Service App drift-check token propagation to `tofu` when `service.github_app.drift_check` is enabled.
- `github-settings-drift` (new): Nightly Argo WorkflowTemplate, CronWorkflow, and Prometheus failure alert for OpenTofu GitHub settings drift checks.

## Impact

- Configuration & CLI: adds optional `repo` to `tf.stacks[]`, JSON-serializes `BaseModel` items in `devops config get --json`, and mints `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` tokens for `devops tf drift` / `plan` when `drift_check` is true.
- Kubernetes base (`k8s/devops/`): adds one WorkflowTemplate, one CronWorkflow, and one alert rule. Sets no root entries in the product ConfigMap (`dan-petty/homelab` overrides provide `tf.stacks` entries).

## Feasibility

- Verified `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`, `service_github_app`, `TFStackConfig`, `tf_child_env`, `prepare_tf_stack_run`, and `read_plan_drift` in source.
- Verified `k8s/devops/networkpolicy.yaml` already permits API server TCP 6443 (`argo-workflow-egress`) and public HTTPS 443 (`devops-default-perimeter-egress`).
- Verified `dan-petty/homelab#523` created ServiceAccount `github-settings-drift` in `devops` and Role/RoleBinding in `tofu-state`.

## Existing Tool Considered

- OpenTofu with provider `integrations/github` plans drift against Kubernetes state Secrets; Argo Workflows (ADR 0008) schedules parallel per-stack steps; Prometheus controller metrics and Alertmanager notify on failures. Building from existing primitives (~150k tokens) avoids any custom controller or token-minting sidecar.
