# Proposal: #9201

## Why

Two product alerts fire on events that need no action, and two failures fire no alert (#9201). The issue records, over the 7 days to 2026-12-09: 289 firing alert-hours of `RoadmapToolErrorsRise`, including a rise to 0.96 % on 3 refused calls in 313 calls, and about 14 hours of `RoadmapServiceGitHubThrottled` in 50 episodes, which pages `critical` for a pacing wait of 2.35 s at a remaining budget ratio of 0.161. In the same period no rule read `devops_cli_valkey_cache_errors_total` (0 selectors of it in the rule file), so a stale ACL refused 278,000 cache commands from 2026-12-05 22:00 to 2026-12-09 14:42 UTC with no alert, and no rule read `litellm_spend_metric_total` (0 selectors of it in the rule file), so the daily coverage of the devops-cli spend against the gateway spend fell to 0.52 to 0.62 from 12-04 to 12-07 and no alert fired.

## What Changes

- `RoadmapToolErrorsRise` keeps the 2-times rule and adds `and on (row, tool)` floors of at least 10 errors and a 24-hour ratio of at least 0.05, and waits `for: 1h`. On the 7 days of the issue it keeps 21.5 of 287 alert-hours, on 3 series.
- `RoadmapServiceGitHubThrottled` fires on the budget that remains, not on a pacing wait: `min by (job, resource)` of `last_over_time(devops_cli_github_rate_limit_remaining[30m]) / last_over_time(devops_cli_github_rate_limit_limit[30m])` below 0.1 for `core` and `graphql`, `for: 10m`, `severity: warning`. The per-wait count of `devops_cli_github_throttle_wait_seconds` and its comment go, and `code_search` stays out because its normal low is 0.1. The devops-cli dashboard keeps the wait count.
- The group `ai-spend` gains `AiSpendTelemetryCoverageLow`: `(sum(increase(devops_cli_ai_spend_usd_total{provider="gateway"}[6h])) or vector(0)) / sum(increase(litellm_spend_metric_total[6h])) < 0.8 and sum(increase(litellm_spend_metric_total[6h])) >= 0.5`, `for: 1h`, `severity: warning`, with a row in the Alerting table.
- `HostedSpendDailyHigh` reads `(sum(increase(litellm_spend_metric_total[24h])) or vector(0)) + (sum(increase(devops_cli_ai_spend_usd_total{provider!="gateway"}[24h])) or vector(0)) > 25`, the sum that the panel "Cloud spend in range" of `k8s/devops/dashboards/ai-spend.json` uses.
- `ClaudeSpendDailyHigh` reads `sum(increase(litellm_spend_metric_total{model="claude-sonnet-5-5"}[24h])) > 15`, so a day whose devops-cli series is missing still alerts.
- A new group `valkey-cache` holds `ValkeyCacheCommandsRefused`: `sum by (job, error) (increase(devops_cli_valkey_cache_errors_total{error=~"reply|auth"}[30m])) > 100`, `for: 15m`, `severity: warning`, and its description names `devops k8s push-secrets --plan` as the first check.
- The promtool case files of `roadmap-service-tools`, `roadmap-service` and `ai-spend` change, a new `tests/fixtures/prometheus_rules/valkey_cache_tests.yaml` joins `RULE_GROUP_TESTS` of `tests/prometheus/test_k8s_monitoring_alerting.py`, `SERVED_SERIES` gains the six metric names that the rules of the four groups select and the set lacks (the four of the new expressions and the two that `RoadmapServiceJobCreateRefused` and `RoadmapServiceRoundsFailing` select today), a test runs the real expressions of the four changed groups against it, and the Alerting table of `k8s/README.md` and the Alerts section of `docs/CLUSTER.md` follow the rules.
- The change carries a spec delta: a page, its severity and its runbook row are behavior that a consumer observes.

## Capabilities

### New Capabilities

- `valkey-cache-alerts`: the group `valkey-cache`, its alert over `devops_cli_valkey_cache_errors_total`, and its case file.

### Modified Capabilities

- `roadmap-tool-errors`: the requirement "Tool error alert" gains the error floor, the ratio floor and the 1-hour wait.
- `roadmap-service-alerts`: the requirement "The roadmap Service has its own alert group" moves the throttle to the warning alerts, "Each selector names the Service" admits the stage Job for the throttle, and "A refused identity and a throttle are critical" becomes a refused identity that is critical and a low GitHub budget that warns.
- `ai-spend-alerts`: "The spend alerts have their own rule group", "A high Claude spend warns" and "A high hosted spend warns" read the gateway counter, and a new requirement holds `AiSpendTelemetryCoverageLow`.

## Impact

- `k8s/devops/monitoring/prometheus-rules-values.yaml`.
- `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`, `tests/fixtures/prometheus_rules/ai_spend_tests.yaml`, and the new `tests/fixtures/prometheus_rules/valkey_cache_tests.yaml`.
- `tests/prometheus/test_k8s_monitoring_alerting.py`: `SERVED_SERIES`, the test of the served series of the four groups, the group constant and its case file.
- Follow-up in dan-petty/homelab: #1382 (the comment and the `ignoreLabelsValue` entry of `devops_cli_ai_spend_usd_total` in `k8s/monitoring/pint-watch-config.yaml`).
- `k8s/README.md` and `docs/CLUSTER.md`.
- No dependency, no manifest, no workflow, no dashboard and no code under `src/` changes. The change fits one pull request.

## Feasibility

Confirmed in this checkout on 2026-12-12, with no request to the cluster and no request to GitHub:

- `grep -c devops_cli_valkey_cache_errors_total k8s/devops/monitoring/prometheus-rules-values.yaml` gives 0, and the same count for `litellm_spend_metric_total` gives 0. So no rule reads either counter, and the two failures of the issue fire nothing.
- The rule `RoadmapToolErrorsRise` in `k8s/devops/monitoring/prometheus-rules-values.yaml` has the floors `> 0` and `>= 50` and `for: 0m`, so a rise of 2 times with 3 errors fires. The rule `RoadmapServiceGitHubThrottled` is `count_over_time(devops_cli_github_throttle_wait_seconds{job=~"roadmap-service|roadmap-stage"}[15m]) > 0` with `severity: critical` and `for: 0m`, so each pacing wait pages. The spend rules `ClaudeSpendDailyHigh` and `HostedSpendDailyHigh` read only `devops_cli_ai_spend_usd_total`, and their descriptions name `end_user`, a label of the gateway counter.
- The instruments serve the labels that the new expressions read: `devops_cli_valkey_cache_errors_total` has `op` and `error` with `reply` and `auth` among its values (`VALKEY_CACHE_ERRORS_TOTAL` in `src/devops_cli/telemetry/instruments.py`), `devops_cli_github_rate_limit_remaining` and `devops_cli_github_rate_limit_limit` are gauges with `resource` (`GITHUB_RATE_LIMIT_REMAINING` and `GITHUB_RATE_LIMIT_LIMIT` in `src/devops_cli/telemetry/instruments.py`, emitted in `src/devops_cli/github/rate_limiter.py`), and `devops_cli_ai_spend_usd_total` has `provider` with `gateway` (`src/devops_cli/ai/spend/ledger.py`).
- The two expressions of the issue mirror the panels of `k8s/devops/dashboards/ai-spend.json`: "Cloud spend in range" is `(sum(increase(litellm_spend_metric_total[$__range])) or vector(0)) + (sum(increase(devops_cli_ai_spend_usd_total{provider!="gateway"}[$__range])) or vector(0))`, and "devops-cli coverage of gateway spend" is `sum(increase(devops_cli_ai_spend_usd_total{provider="gateway"}[$__range])) / sum(increase(litellm_spend_metric_total[$__range]))`. Both come from #4724.
- Each acceptance case of the issue passes in a scratch copy of the three changed groups, with `promtool, version 3.17.0`: `RoadmapToolErrorsRise` quiet at 3 refused calls in 312 calls (0.96 %) and firing at 14 errors in 240 calls (6 %), and quiet at the 187th hour and firing at the 188th hour on a 3-times rise of 60 calls; `RoadmapServiceGitHubThrottled` quiet for a 2 s wait at a ratio of 0.5 and firing at a `core` ratio of 0.05 at the 10th minute as `warning`, with `code_search` at its normal low of 0.1; `AiSpendTelemetryCoverageLow` quiet at 2h and firing at 3h at a ratio of 0.5 with 2 USD, firing with no devops-cli series, and quiet at 0.3 USD; `HostedSpendDailyHigh` firing on 26 USD with no devops-cli series; `ClaudeSpendDailyHigh` firing on 16 USD; `ValkeyCacheCommandsRefused` quiet at 18m and firing at 19m at 1,000 reply errors in 30 minutes, and quiet at 20.
- `pint --offline lint k8s/devops/monitoring/prometheus-rules-values.yaml` exits 0 today with 6 warnings, and it exits 0 with 7 warnings on the changed file: the new one is `promql/impossible` on `HostedSpendDailyHigh`, the dead `vector(0) + vector(0) > 25` branch that the issue's expression carries. No finding reaches `Bug`.
- `SERVED_SERIES` in `tests/prometheus/test_k8s_monitoring_alerting.py` names none of the four metrics that the new expressions will select, nor `devops_cli_service_job_create_refused` and `devops_cli_service_round_failures_total` that 2 rules of `roadmap-service` select today, and `k8s/README.md` holds no row for `AiSpendTelemetryCoverageLow` or `ValkeyCacheCommandsRefused` (`grep -c` gives 0 for each), so the alert-table check `check_alerting_table` fails until both rows exist.
- The cluster data of the issue (alert-hours, spend totals, the 278,000 refused commands) is the issue's own measurement. This checkout has no Prometheus, so the plan does not measure it again; it reproduces each reported case as a promtool case instead.

## Existing Tool Considered

The alternatives check of 2026-12-11 in the issue body records the verdict `none` and names no tool. The two tools that cover this ground are already in use: `promtool test rules` runs the unit tests of each group of the file, and `pint --offline lint` checks the expressions of the file, as the counts above show. No open tool covers rules for a gateway-spend coverage of one project or for the reply errors of one Valkey cache, and the issue asks for no new tool.

The change builds no code and no tool. It edits one values file, three case files, one new case file, two test constants and two documents, for about 20,000 tokens and about half a day to write, keep and fix. It deletes the per-wait expression of `RoadmapServiceGitHubThrottled` and its comment, and the two promtool cases that hold a throttle sample.
