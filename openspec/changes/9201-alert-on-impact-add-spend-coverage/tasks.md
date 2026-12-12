# Tasks

## 1. The tool error floors (behavior)

- [ ] 1.1 Change the two cases of `RoadmapToolErrorsRise` in `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml`: the 3-times rise of 60 calls asserts quiet at the 187th hour and firing at the 188th hour, and the 40-call case stays quiet at the 192nd hour. Add the case of 3 refused calls in 312 calls (a baseline of 0.23 % that rises to 0.96 %, quiet at the 192nd hour), the case of 10 errors in 240 calls (4 %, quiet at the 192nd hour) and the case of 14 errors in 240 calls (6 %, quiet at the 192nd hour and firing at the 193rd hour).
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
- [ ] 1.2 Add the two floors and the wait to `RoadmapToolErrorsRise` in `k8s/devops/monitoring/prometheus-rules-values.yaml` (`:485-503`): replace the `> 0` floor of the 24-hour errors with `>= 10`, keep the `>= 50` call floor, add `and on (row, tool)` over the 24-hour ratio `>= 0.05`, set `for: 1h`, and name the floors and the wait in the description.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`

## 2. The GitHub budget (behavior)

- [ ] 2.1 Replace the two throttle cases of `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml` with the cases of the budget rule: one throttle wait of 2 s for `core` at a ratio of 0.5 stays quiet, a `core` budget of 250 of 5,000 is quiet at the 9th minute and fires at the 10th minute with the severity `warning`, a `graphql` budget under 0.1 of the job `roadmap-stage` fires, and a `code_search` budget at its normal low of 0.1 beside a workstation series under `job="devops-cli"` stays out.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
- [ ] 2.2 Replace the expression of `RoadmapServiceGitHubThrottled` in the group `roadmap-service` of `k8s/devops/monitoring/prometheus-rules-values.yaml` (`:88-95`) with `min by (job, resource) (devops_cli_github_rate_limit_remaining{job=~"roadmap-service|roadmap-stage", resource=~"core|graphql"} / devops_cli_github_rate_limit_limit{job=~"roadmap-service|roadmap-stage", resource=~"core|graphql"}) < 0.1`, set `for: 10m` and `severity: warning`, delete the comment above the alert that explains the per-wait count, and rewrite the summary and the description to name the job, the resource and the budget. Keep the suffix `(docs/CLUSTER.md, Roadmap service)`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`

## 3. The spend coverage and the gateway counter (behavior)

- [ ] 3.1 Rewrite the cases of `tests/fixtures/prometheus_rules/ai_spend_tests.yaml` on `litellm_spend_metric_total` with the labels `job`, `api_provider`, `model` and `end_user`: 16 USD of `claude-sonnet-5-5` in 24 hours and 1 USD per hour of the same model each fire the Claude alert only, a counter of 10 USD that resets and rises by 13 USD fires it, two callers of 11 USD fire it, a normal day of 5.59 USD with a matching `devops_cli_ai_spend_usd_total{provider="gateway"}` series stays quiet, another hosted model of 30 USD fires the hosted alert only, 26 USD with no devops-cli series fires the hosted alert, `gemini-3-pro` at 21 USD plus two `provider="ollama"` series of 4.5 USD fire the hosted alert, and no spend series stays quiet. Add the three coverage cases: 1 USD of 2 USD over 6 hours is quiet at the 2nd hour and fires at the 3rd hour, 2 USD with no devops-cli series fires at the 3rd hour, and 0.3 USD stays quiet at the 3rd hour.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
- [ ] 3.2 Change `ClaudeSpendDailyHigh` to `sum(increase(litellm_spend_metric_total{model="claude-sonnet-5-5"}[24h])) > 15` and `HostedSpendDailyHigh` to `(sum(increase(litellm_spend_metric_total[24h])) or vector(0)) + (sum(increase(devops_cli_ai_spend_usd_total{provider!="gateway"}[24h])) or vector(0)) > 25`, add `AiSpendTelemetryCoverageLow` with `(sum(increase(devops_cli_ai_spend_usd_total{provider="gateway"}[6h])) or vector(0)) / sum(increase(litellm_spend_metric_total[6h])) < 0.8 and sum(increase(litellm_spend_metric_total[6h])) >= 0.5`, `for: 1h` and `severity: warning`, and change the comment of the group `ai-spend` to name the gateway counter `litellm_spend_metric_total` and the devops-cli counter with `provider!="gateway"`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`

## 4. The Valkey cache refusals (behavior)

- [ ] 4.1 Add `tests/fixtures/prometheus_rules/valkey_cache_tests.yaml` with the cases of the new group: a reply error counter that grows by 1,000 in 30 minutes is quiet at the 18th minute and fires at the 19th minute and at the 30th minute with the job and the error `reply`, a counter that grows by 20 in 30 minutes stays quiet, and a counter of the error `budget` that grows by 1,000 in 30 minutes stays quiet. Add `test_the_spend_and_cache_series_are_served` to `tests/prometheus/test_k8s_monitoring_alerting.py`, which asserts that `SERVED_SERIES` holds `devops_cli_valkey_cache_errors_total`, `litellm_spend_metric_total`, `devops_cli_github_rate_limit_remaining` and `devops_cli_github_rate_limit_limit`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
- [ ] 4.2 Add the group `valkey-cache` to `k8s/devops/monitoring/prometheus-rules-values.yaml` with the alert `ValkeyCacheCommandsRefused`, the expression `sum by (job, error) (increase(devops_cli_valkey_cache_errors_total{error=~"reply|auth"}[30m])) > 100`, `for: 15m`, `severity: warning`, a summary that names the job and the count, and a description that names `devops k8s push-secrets --plan` as the first check and ends with `(k8s/README.md, Alerting)`. In `tests/prometheus/test_k8s_monitoring_alerting.py` add the constant `VALKEY_CACHE_GROUP = "valkey-cache"`, the constant `VALKEY_CACHE_RULE_TESTS`, the entry in `RULE_GROUP_TESTS` and the four names in `SERVED_SERIES`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`

## 5. The documents (documents)

- [ ] 5.1 In the Alerting table of `k8s/README.md`, move `RoadmapServiceGitHubThrottled` from the critical row to a warning row of its own with `for: 10m` and the budget check, rewrite the `RoadmapToolErrorsRise` row with the floors and `for: 1h`, rewrite the `ClaudeSpendDailyHigh` and `HostedSpendDailyHigh` rows on the gateway counter, and add a row for `AiSpendTelemetryCoverageLow` and a row for `ValkeyCacheCommandsRefused` whose first step is `devops k8s push-secrets --plan`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
- [ ] 5.2 In the Alerts section of `docs/CLUSTER.md`, rewrite the row of `RoadmapServiceGitHubThrottled` (warning, the budget of `core` and `graphql` under 0.1 for 10 minutes) and the row of `RoadmapToolErrorsRise` (the floors and the 1-hour wait).
  - Verification: `$ uv run devops docs check`
- [ ] 5.3 Validate the change artifacts.
  - Verification: `$ uv run devops openspec validate 9201-alert-on-impact-add-spend-coverage --strict`

## Workflow follow-up

- Archive the change as the last commit of the pull request: `uv run devops openspec archive 9201-alert-on-impact-add-spend-coverage`.
- Pending an agent: after the deploy, run `uv run devops prometheus rules list` and post in one comment the rows of the groups `valkey-cache` and `ai-spend`: the output must show `ValkeyCacheCommandsRefused` and `AiSpendTelemetryCoverageLow` with health `ok`, and `RoadmapServiceGitHubThrottled` in the group `roadmap-service` with health `ok`.
- Pending an agent: 7 days after the deploy, run `uv run devops prometheus query 'sum(count_over_time(ALERTS{alertname=~"RoadmapToolErrorsRise|RoadmapServiceGitHubThrottled", alertstate="firing"}[7d])) / 60'` and post the value in one comment: it must be below 30, against about 303 for the 7 days before the deploy, and the 7 days must hold no change to the outcome classes of a tool.
