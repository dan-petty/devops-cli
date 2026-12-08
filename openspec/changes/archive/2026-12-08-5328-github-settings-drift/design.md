# Design

## Decisions

1. **Drift token selection in `prepare_tf_stack_run` and `tf_child_env`:** When `service.github_app.drift_check` is `true` for a `tf/github` stack plan/drift run, mint an installation token from `service_github_app` (using `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` as `permissions`, resolved against the stack's configured `repo` owner if set) instead of `devops-settings-reader`. Wire `_prepare_tf_stack_run` into `devops tf drift` alongside `devops tf plan` and preserve fallback resolution inside `tf_child_env` so every `tofu` subprocess receives `GITHUB_TOKEN` without reading ambient user tokens.
2. **Parallel per-stack fan-out in Argo Workflows:** `resolve-stacks` calls `devops config get tf.stacks --json` and filters to entries where `repo` is truthy and `path` starts with `tf/github/`. With `tf.stacks` empty by default in the base ConfigMap, `withParam` expands to zero steps cleanly; overrides in `dan-petty/homelab` add entries.
3. **Combined `drift` + `plan` exit propagation:** `plan-stack` runs `devops tf init`, `devops tf drift`, and `devops tf plan -detailed-exitcode -lock=false`, capturing both exit codes so both drift output and the full diff run even when `devops tf drift` returns exit 2, and exits non-zero if either fails or detects drift.
4. **Timeout nesting and least-privilege credentials:** Command timeout (`900s`) < step timeout (`1800s`) < Workflow `activeDeadlineSeconds` (`3600s`). `plan-stack` mounts `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` via `secretKeyRef` only, sets `automountServiceAccountToken: true` for ServiceAccount `github-settings-drift` (`KUBE_IN_CLUSTER_CONFIG=true`), and omits unrelated keys from Secret `devops-cli`.
5. **First-failure alert detection:** `GitHubSettingsDriftFailed` in group `argo-workflows` combines `increase(...[1h]) > 0` with `... unless ... offset 1h` on `argo_workflows_workflowtemplate_triggered_total{name="github-settings-drift",phase="Failed"}` so the very first failure sample triggers immediately while healthy `Succeeded` runs stay quiet.

## Rejected alternatives

- **Using `devops-settings-reader` for nightly plans:** GitHub omits merge settings when Contents write is absent (integrations/terraform-provider-github#3382), producing false drift every night.
- **Using GitHub provider `app_auth` block:** Accepts only `app_id`, `installation_id`, and `pem_file` without permission scoping, granting all installation permissions.
- **Listing roots directly in base manifests:** Violates the product/environment separation in `k8s/README.md`; config overrides select roots dynamically.
- **Separate secret-copy or `envFrom` across all keys of `devops-cli`:** Unnecessarily exposes gateway, Valkey, Qdrant, and Firecrawl keys to drift plan pods.
