# Proposal: #10217

## Why

The warning alert `RoadmapServiceModelRequestsHigh` fires on the normal load of the roadmap Service, so it stays active with no defect to fix (#10217). The rule fires above a fixed line of 352 model requests in one hour that the cache did not answer, and the Service sent 419 in the hour of the incident. The owner comment of 2026-12-16 in #10217 reads the rule over 7 days of Prometheus: the hourly count of the Service has a p50 of 170, a p95 of 427, a p99 of 538 and a maximum of 614, so the fixed line is below the p95 of normal work. The alert fired in 13 of 148 hours (9 %), and in 9 of those hours the 3-hour mean was also above 352.

## What Changes

- `RoadmapServiceModelRequestsHigh` fires above 3 times the median hourly count of the last 7 days, and at least 352, after `for: 30m`, in place of a fixed 352 after `for: 0m`. On the load of 2026-12-16 the median is 170 and the limit is 510, above the p95 of 427 and below the p99 of 538.
- The description of the alert names the derived limit and its floor.
- The 4 promtool cases of the fixed line in `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml` go. A new case file `tests/fixtures/prometheus_rules/roadmap_service_model_requests_tests.yaml`, with `evaluation_interval: 1h`, holds the cases of the derived limit: a steady 200 requests an hour stays quiet, a burst of 700 an hour after 7 days at 168 fires, a baseline of 0 stays quiet at 200 an hour and fires at 400, the model requests of the stage Jobs count with those of the Service, and a burst more than 7 days back stays out of the median.
- `ROADMAP_SERVICE_GROUP_TESTS` of `tests/prometheus/test_k8s_monitoring_alerting.py` gains the new case file, as the fourth case file of the group `roadmap-service` at a 1-hour interval.
- The Alerts section of `docs/CLUSTER.md` and the Alerting table of `k8s/README.md` state the derived limit, the floor, the median of 2026-12-16 and the wait of 30 minutes.
- The change carries a spec delta: the line at which a page fires is behavior that a person who is paged observes.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-alerts`: the requirement "A high request volume warns" replaces the fixed line of 352 model requests in one hour with 3 times the median hourly count of the last 7 days, at least 352, after 30 minutes.

## Impact

- `k8s/devops/monitoring/prometheus-rules-values.yaml`: the rule `RoadmapServiceModelRequestsHigh` of the group `roadmap-service`, and the comment above it.
- `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`: 4 cases of the alert go.
- New `tests/fixtures/prometheus_rules/roadmap_service_model_requests_tests.yaml`.
- `tests/prometheus/test_k8s_monitoring_alerting.py`: the constant of the new case file and its entry in `ROADMAP_SERVICE_GROUP_TESTS`.
- `docs/CLUSTER.md` and `k8s/README.md`.
- No dependency, no manifest, no workflow, no dashboard and no code under `src/` changes. The change fits one pull request.

## Feasibility

Confirmed in this checkout on 2026-12-16, with no request to the cluster and no request to GitHub:

- The rule `RoadmapServiceModelRequestsHigh` is at `k8s/devops/monitoring/prometheus-rules-values.yaml:286-298`: `sum((last_over_time(...[1h]) unless last_over_time(...[1h] offset 1h)) or increase(...[1h])) > 352`, `for: 0m`, and its description reads "The roadmap Service sent more than 352 model requests in one hour". `git grep -c 352` gives 2 in the values file, 1 in `docs/CLUSTER.md:166`, 1 in `openspec/specs/roadmap-service-alerts/spec.md:111` and 3 in the descriptions of the 4 cases of `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml:683-746`. `devops_cli_ai_requests_total` appears on 3 lines of the values file, all of that one rule, so no other rule reads the counter.
- The 4 cases of the alert in `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml` run at `evaluation_interval: 1m` for 90 to 115 minutes. A rule that reads the last 7 days needs 168 hours of data, and at 1 minute a case of 190 hours makes 11,400 rounds of the group, over `MAX_PROMTOOL_ROUNDS = 1_000` (`tests/prometheus/test_k8s_monitoring_alerting.py:257`). A group whose cases need two evaluation intervals has one case file for each (`tests/prometheus/test_k8s_monitoring_alerting.py:182-183`), as the group `roadmap-service-activity` does with `roadmap_service_activity_hourly_tests.yaml`.
- `promtool, version 3.17.0`, on a copy of the values file with the derived expression: `promtool check rules` exits 0 on the group `roadmap-service` (20 rules). `promtool test rules` at `evaluation_interval: 1h` passes the 7 cases of the new file over the real 20-rule group in 6 s:
  - a steady 200 requests an hour that the cache did not answer, for 190 hours: quiet, and `promql_expr_test` of the limit expression gives 600;
  - 168 requests an hour for 7 days, then 700 an hour: quiet at the 169th hour, and firing at the 170th hour with the summary 700, and the limit expression gives 504;
  - 0 requests an hour for 7 days, then 200 an hour: quiet at the 173rd hour; then 400 an hour: firing at the 173rd hour with the summary 400 (the floor of 352);
  - the Service at 120 and the stage Jobs at 48 an hour for 7 days, then 400 and 300: quiet at the 169th hour, and firing at the 170th hour with the summary 700;
  - a stream of 168 requests an hour for 7 days beside a new series of another operation that starts with 400 an hour: quiet at the 169th hour, and firing at the 170th hour with the summary 568;
  - 720 an hour for the first 4 hours, 160 an hour for the next 170 hours, then 720 an hour: quiet at the 174th hour, and firing at the 177th hour with the summary 720, and the limit expression gives 480, so the burst more than 7 days back is out of the median.
- `pint --offline lint k8s/devops/monitoring/prometheus-rules-values.yaml` exits 0 with 63 warnings on the file of `main` and with 63 warnings on the copy with the derived expression; no finding names the rule.
- `tests/prometheus/test_k8s_monitoring_alerting.py` writes the group `roadmap-service` to the rule file that a case file names and runs `promtool test rules` on a copy (`test_promtool_accepts_every_alert_rule`), so the new case file runs in the same test. `check_alerting_table` checks only that each active alert has a row in `k8s/README.md`; no check compares a threshold of a rule with `docs/CLUSTER.md`, and `uv run devops docs check` passes today in 43 s and checks paths and command lines, not thresholds. The row of `docs/CLUSTER.md` is therefore proved by a grep, and `devops docs check` proves that its code spans resolve.
- The counts of the incident (419 requests in the hour, 13 of 148 hours above 352, p50 170, p95 427, p99 538, maximum 614, 9 repositories in `service.repos`) are the measurement of the owner comment of 2026-12-16 in #10217, read from Prometheus. This checkout has no Prometheus, so the plan does not measure them again; it reproduces the decisions that the derived limit makes as promtool cases.

## Existing Tool Considered

The alternatives check of 2026-12-16 in the issue body records the verdict `partly` and names `litellm` (https://deps.dev/pypi/litellm, MIT, maintained), the gateway that the project already uses. LiteLLM caps model requests and tokens per minute for each key, refuses a request over the cap with HTTP 422 or 429, and sends an alert when a key reaches its cap. It finds no cause of the volume, and it changes no threshold of the alert rule or of `docs/CLUSTER.md`; the cap tiers need a LiteLLM Enterprise license. The volume of this issue is the normal load of 9 repositories, and the spend is about 4.7 USD a day on the gateway ledger, so a cap changes nothing that the alert does not already watch.

The tools already in use cover the rest of the need: `promtool test rules` runs the cases of the group, `pint --offline lint` checks the expression, and the dashboards keep the counts. The change builds no code and no tool: it edits one rule of one values file, 2 case files, one test constant and 2 documents, for about 15,000 tokens and about half a day to write, keep and fix. It deletes no internal code: it deletes the 4 promtool cases of the fixed line and the fixed 352 of the rule and of its description.
