# Design

## Decisions
- Use Argo Workflows `WorkflowTemplate` + `CronWorkflow` named `roadmap-resolve` in `k8s/devops/` (following `rag-ingest` and `infra-drift`) so Argo handles the `15 */4 * * *` `UTC` cron, `Forbid` concurrency, `startingDeadlineSeconds: 3600`, `activeDeadlineSeconds: 3600`, and exit-75 retry strategy.
- Hold `steward: "1"` in `ConfigMap roadmap-limits` (`k8s/devops/configmap-roadmap-limits.yaml`) and reference it alongside `mutexes: [{name: resolve}]` in `spec.synchronization` of `WorkflowTemplate roadmap-resolve`.
- Pass `["roadmap", "resolve", "--plan", "--limit", "5"]` on the container (`ghcr.io/dan-petty/devops-cli/service:set-by-environment`), set `automountServiceAccountToken: false` with `executor.serviceAccountName: argo-executor`, and mount only `DEVOPS_CLI_AI_API_KEY` via `secretKeyRef` (no `envFrom` on `devops-cli`, keeping the GitHub App private key out of the main container).
- Carry the four ADR 0022 labels (`app.kubernetes.io/name: devops-cli-job`, `app.kubernetes.io/component: roadmap-resolve`, `app.kubernetes.io/part-of: devops-cli-stack`, `app.kubernetes.io/managed-by: roadmap-service`) on both objects and `spec.podMetadata.labels` + `OTEL_SERVICE_NAME: roadmap-resolve`.
- Add `roadmap.resolve.mode: plan`, `roadmap.resolve.repos: [owner/repo]`, and `roadmap.resolve.limit: 5` identically in both `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` (preserving `tests/k8s/test_k8s_configmap.py` sandbox parity), and declare `mode`, `repos`, and `limit` on `RoadmapResolveConfig` (`src/devops_cli/config/settings.py`, `src/devops_cli/config/defaults.py`) plus keep `roadmap.resolve.repos` synced in `render_devops_configmap_content` (`src/devops_cli/k8s/configmap.py`).
- Register the ConfigMap in `PRODUCT_MANIFESTS_BY_STACK["devops"]` and the WorkflowTemplate/CronWorkflow in `PRODUCT_POST_HELM_BY_STACK["devops"]` (`src/devops_cli/commands/k8s/stack_lifecycle.py`), and document them in `k8s/README.md` and `docs/CLUSTER.md`.

## Rejected alternatives
- Kubernetes `CronJob`: ADR 0021 moves scheduled roadmap work to Argo Workflows so mutexes, semaphores, and retry expressions work uniformly.
- `envFrom: secretRef: name: devops-cli` in the main container: would expose `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, violating ADR 0030 and the `#4809` no-token rule.
- Adding a Python unit test that parses and asserts YAML manifest values: forbidden by CT1 in `docs/SERVICE_PATTERNS.md`; instead prove manifests with `kubectl kustomize k8s/devops`, `argo lint --offline`, `uv run devops ci --check --only kube-linter`, and existing stack/configmap tests.
