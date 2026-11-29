## Context

The LLM gateway configuration and monitoring stack live in `dan-petty/homelab`, and `dan-petty/homelab#310` adds the matching Prometheus ingress rule selecting `app.kubernetes.io/name: openrouter-reconcile` in namespace `devops`. In `devops-cli`, we add the reconciliation logic, CLI command, Kubernetes manifests, Secret row, NetworkPolicy egress rule, and Prometheus alert rule.

## Decisions

1. **Prometheus reader (`gateway_openrouter_spend`)**:
   - Reuses `PrometheusClient(base_url, level)` which already uses `http_client(level, retries=SERVICE_READ_RETRY)` (`ReadRetryTransport` in `src/devops_cli/http/retry.py`), retrying refused connections (`httpx2.ConnectError`) with exponential backoff + jitter so `kube-router` pod admission delays do not fail the first query.
   - Evaluates `sum(increase(litellm_spend_metric_total{api_provider="openrouter"}[1d]))` at `(day + timedelta(days=1))` `T00:00:00Z`.
2. **OpenRouter Activity reader (`openrouter_activity_spend`)**:
   - Requests `GET https://openrouter.ai/api/v1/activity?date=YYYY-MM-DD` with `Authorization: Bearer <api_key>` using `http_client(EgressLevel.PUBLIC, retries=SERVICE_READ_RETRY)`.
   - Sums `float(row["usage"])` over rows in `data` whose `date` equals `YYYY-MM-DD` (or starts with `YYYY-MM-DD`, ignoring rows for other days).
3. **CLI command (`ai cost reconcile-openrouter` / `ai spend reconcile-openrouter`)**:
   - Accepts optional `--day` (`YYYY-MM-DD`, defaulting to yesterday UTC), `--tolerance` (`5.0` percent default), `--format`, and `--dry-run`.
   - Uses `@dry_run_class("request-plan")` and renders both planned `GET` requests under `--dry-run`.
   - Computes percentage difference against the activity total (`abs(gateway - activity) / activity * 100` when `activity > 0`; `100.0` when `activity == 0` and `gateway > 0`; `0.0` when both are `0.0`), prints both USD totals and percentage difference, and exits `1` when difference `> tolerance` (or `0` when `<= tolerance`).
4. **Kubernetes resources & Secrets**:
   - Secret `devops/openrouter-activity` (`required=False`, listed in `OPTIONAL_FEATURE_SECRETS`) adopts `DEVOPS_CLI_OPENROUTER_API_KEY` from `llm/llm-gateway-secrets` (`openrouter-api-key`).
   - CronJob `openrouter-reconcile` runs daily in namespace `devops` with pod label `app.kubernetes.io/name: openrouter-reconcile`, args `["ai", "spend", "reconcile-openrouter"]`, `DEVOPS_CLI_PROMETHEUS_URL=http://prometheus-server.monitoring.svc.cluster.local:9090`, `K8S_CONTEXT=homelab-k3s`, `POD_NAMESPACE` downward API, and `DEVOPS_CLI_OPENROUTER_API_KEY` from `secretKeyRef` (`openrouter-activity`).
   - NetworkPolicy `openrouter-reconcile-egress` (`policyTypes: [Egress]`) selects `app.kubernetes.io/name: openrouter-reconcile` and permits TCP 9090 to `monitoring`.
   - Prometheus group `openrouter-reconcile` alerts (`OpenRouterReconcileJobFailed`) on `kube_job_status_failed{namespace="devops", job_name=~"openrouter-reconcile-.+"} > 0`.
