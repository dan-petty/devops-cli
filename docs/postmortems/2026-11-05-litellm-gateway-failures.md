# Postmortem: LLM Gateway Request Failures to 2026-11-05

## Summary

Between `2026-10-24` and `2026-11-05`, failed requests through the LiteLLM proxy gateway exceeded the error budget of SLO 3 (`LlmGatewayRequests`, 99.5 % objective). On the 30-day dashboard window recorded on `2026-11-13` (`#4709`), availability fell to `99.38 %` across `n = 129,417` requests, using `124 %` of the 30-day error budget with a peak of `346` failed requests in one day. Failure counts dropped to at most `8` failed requests per day starting `2026-11-07`. Daily breakdowns by model group and error class are unavailable because the cluster Prometheus and Loki retention windows expired before analysis.

## Impact

- **SLI**: `99.38 %` request success across `n = 129,417` valid requests (`#4709`, measured `2026-11-13T16:20:00Z`).
- **30-day dashboard window (`#4709`)**: `124 %` of the 30-day error budget spent (`1 - 0.9938 = 0.0062` error ratio against `0.005` budget).
- **28-day SLO window (`docs/guidelines/sre.md`, `k8s/devops/monitoring/slos/llm-gateway-requests.yaml`)**: `LlmGatewayRequests` evaluates good requests over total requests across a 28-day window (`0.005` error budget; pinned query below).
- **Peak and recovery**: `346` failed requests on the highest day during `2026-10-24` to `2026-11-05`, decreasing to at most `8` failures per day since `2026-11-07`.

### Figures and queries

| Metric | Value | Store | Pinned query and parameters | Measured at |
| :--- | :--- | :--- | :--- | :--- |
| Request success SLI | `99.38 %` (`n = 129,417`) | Prometheus | `1 - sum(increase(litellm_proxy_failed_requests_metric_total[30d])) / sum(increase(litellm_proxy_total_requests_metric_total[30d]))` (`start=2026-10-14T16:20:00Z`, `end=2026-11-13T16:20:00Z`, dashboard 30-day window of `#4709`) | `2026-11-13T16:20:00Z` |
| Total request count | `129,417` | Prometheus | `sum(increase(litellm_proxy_total_requests_metric_total[30d]))` (`start=2026-10-14T16:20:00Z`, `end=2026-11-13T16:20:00Z`) | `2026-11-13T16:20:00Z` |
| 28-day SLO budget query | Pinned SLO error ratio | Prometheus | `sum(increase(litellm_proxy_failed_requests_metric_total[28d])) / sum(increase(litellm_proxy_total_requests_metric_total[28d]))` (`start=2026-10-16T16:20:00Z`, `end=2026-11-13T16:20:00Z`, 28-day SLO window) | `2026-11-13T16:20:00Z` |
| Highest single day failures | `346` | Prometheus | `sum(increase(litellm_proxy_failed_requests_metric_total[1d]))` (`start=2026-10-24T00:00:00Z`, `end=2026-11-13T16:20:00Z`, `step=86400s`) | `2026-11-13T16:20:00Z` |
| Post-incident daily failures | `<= 8` per day since `2026-11-07` | Prometheus | `sum(increase(litellm_proxy_failed_requests_metric_total[1d]))` (`start=2026-11-07T00:00:00Z`, `end=2026-11-13T16:20:00Z`, `step=86400s`) | `2026-11-13T16:20:00Z` |
| Aged-out daily check | `No results.` | Prometheus | `sum(increase(litellm_proxy_failed_requests_metric_total[1d] offset 41d))` (`start=2026-10-24T00:00:00Z`, `end=2026-10-25T00:00:00Z`) | `2026-12-05T12:58:00Z` |
| Error-class log split | `No results.` | Loki | `{container="gateway"} \|= "error"` (`start=2026-10-24T00:00:00Z`, `end=2026-11-05T23:59:59Z`) | `2026-12-05T12:58:00Z` |

### Data gap

The daily failure split by model group and error class for `2026-10-24` to `2026-11-05` is unavailable because both telemetry stores aged out that interval before investigation. In the environment tree of `dan-petty/homelab`, `monitoring/prometheus-values.yaml` sets `retention: 30d`, and `logging/loki-values.yaml` sets `compactor.retention_enabled: true` and `limits_config.retention_period: 720h` (30 days). Running `uv run devops prometheus query 'sum(increase(litellm_proxy_failed_requests_metric_total[1d] offset 41d))'` on `2026-12-05` returned `No results.`, confirming that samples before the 30-day window were deleted. In addition, the `llm-stack` dashboard (`monitoring/dashboards/llm-stack.json` in `dan-petty/homelab`) splits `litellm_proxy_total_requests_metric_total` by `requested_model` and `status_code`, and `litellm_proxy_failed_requests_metric_total` carries no error-class label.

## Timeline

| Time (UTC) | Event |
| :--- | :--- |
| `2026-10-24T00:00:00Z` | Elevated gateway failure period begins inside the recorded 30-day window. |
| `2026-11-05T23:59:59Z` | Elevated gateway failure window ends after reaching a single-day peak of `346` failed requests. |
| `2026-11-07T00:00:00Z` | Daily gateway failures stay at or below `8` per day. |
| `2026-11-11` | Owner sets SLO 3 (`LlmGatewayRequests`, 99.5 % objective, `#4709`). |
| `2026-11-13T16:20:00Z` | Aggregate check measures `99.38 %` availability (`n = 129,417`) and `124 %` 30-day budget consumption (`#5473`). |
| `2026-12-05` | Follow-up query over `2026-10-24` to `2026-11-05` returns `No results.`; action item `#8624` and postmortem recorded. |

## Root Cause

The root cause is not determinable from retained telemetry. Because Prometheus time retention (`30d`) and Loki retention (`720h`) removed all samples and logs for `2026-10-24` through `2026-11-05` prior to analysis, neither a per-day model-group split nor gateway error-class logs remain for that interval. No specific upstream provider, model group, or error class is asserted as the cause without retained evidence.

## Trigger

The trigger is not determinable from retained telemetry because the failure interval aged out of Prometheus and Loki before per-day error logs were captured.

## Detection

The budget overshoot was detected manually on `2026-11-13T16:20:00Z` when evaluating SLO 3 (`LlmGatewayRequests`, set on `2026-11-11` in `#4709`) against the preceding 30-day dashboard window. No automated incident issue existed at the time of the October–November failures because the 28-day Sloth alert rule (`k8s/devops/monitoring/slos/llm-gateway-requests.yaml`) was introduced later.

## Resolution

Failure rates returned to baseline (`<= 8` failures per day) starting `2026-11-07`. Because the 30-day telemetry window aged out, mitigation of future incident visibility is tracked via `#8624` to retain daily gateway failure splits by model group and error class for postmortem analysis.

## Action Items

| Item | Type | Owner role | Issue | State |
| :--- | :--- | :--- | :--- | :--- |
| P2: Add daily export or extended retention for gateway failure splits by model group and error class so postmortems retain aged-out windows | Prevent | Service operator | [#8624](https://github.com/dan-petty/devops-cli/issues/8624) | Open |
