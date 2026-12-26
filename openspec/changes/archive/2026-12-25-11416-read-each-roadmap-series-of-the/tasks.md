# Tasks

## 1. Send each series with the job of its pod

Kind: behavior. Reads: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/prometheus/test_k8s_monitoring_alerting.py`, and the 4 fixtures below. Changes: `tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_activity_hourly_tests.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_activity_tests.yaml`, `tests/fixtures/prometheus_rules/browser_tests.yaml`, then the rules file.

The harness writes the group to the file that `rule_files` names and runs `promtool test rules` on a copy of each fixture (`tests/prometheus/test_k8s_monitoring_alerting.py:813-847`), so `promtool test rules` alone cannot run a fixture. All commands of this group go through that test file.

- [x] 1.1 In `roadmap_service_items_tests.yaml`, give each `devops_cli_roadmap_stalled_items`, `devops_cli_roadmap_parked_items` and `devops_cli_roadmap_items` series `job="roadmap-metrics"`, and each `devops_cli_roadmap_issue_branches` series `job="roadmap-sweep"`. Add the newest-pod cases of decision D5 for the two alerts of the file, and a quiet case with `job="roadmap-service"` for each. Change the note at the top: the count is the value of the newest pod.
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts` (fails before 1.4, passes after 1.5)
- [x] 1.2 In `roadmap_service_activity_hourly_tests.yaml`, give each `devops_cli_roadmap_alternatives_unchecked_items` series `job="roadmap-sweep"` and the instance of a sweep pod. Leave the `devops_cli_web_searches_total` series as they are. Add the two newest-pod cases of decision D5 and the quiet case with `job="roadmap-service"`. In `roadmap_service_activity_tests.yaml`, add the case with the sample at 91m, because the hourly file has no evaluation between two steps of the subquery.
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts` (fails before 1.4, passes after 1.5)
- [x] 1.3 In `browser_tests.yaml`, give each `devops_cli_page_text_fetches_total` series of `roadmap-service` the job of a Job that fetches pages: one firing case has only `roadmap-alternatives`, one has only `roadmap-refine`, and the quiet cases also have `roadmap-task`. Change the expected texts to the texts of task 1.5.
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts` (fails before 1.4, passes after 1.5)
- [x] 1.4 Change the four rules of `k8s/devops/monitoring/prometheus-rules-values.yaml`, and the comment above each:
  - `RoadmapServiceItemStuck`, `RoadmapIssueTwoBranches` and the gauge side of `RoadmapServiceAlternativesNotSearching`: the job of decision D1 and the join of decision D2, with the windows `[30m]`, `[30m]` and `[7d]`, the step of 5 minutes and the join key `repo`. The thresholds, the waits and the counter side do not change.
  - `PageTextFetchesFailing`: `job=~"roadmap-.+"` on each of the 9 matchers. The thresholds, the wait and the shape do not change.
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts`
  - Verification: `$ pint --offline lint k8s/devops/monitoring/prometheus-rules-values.yaml` (111 warnings, as on the base)
- [x] 1.5 Change the summary and the description of `PageTextFetchesFailing` as decision D3 says. Keep the server log, `devops k8s browser-check` and the pointer `(docs/CLUSTER.md, Browser server)`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
- [x] 1.6 Prove that each newest-pod case tests its part of the join. Change one gauge rule at a time and run its fixtures: without `timestamp(x) or` the case at 91m fails, with the key `repo, phase` or `repo, issue` the case of the phase or the issue that went away fails, and without the join each newest-pod case fails.
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts` (fails with each change, passes without them)

## 2. Name the present jobs in the documents

Kind: documents. Reads: `docs/CLUSTER.md`, `k8s/README.md`, `k8s/devops/monitoring/prometheus-rules-values.yaml`. Changes: `docs/CLUSTER.md`, `k8s/README.md`.

- [x] 2.1 Change the 3 places of `docs/CLUSTER.md` that decision D3 names, and the row of `PageTextFetchesFailing` in `k8s/README.md`. Do not change the rows of `RoadmapServiceItemStuck` and `RoadmapIssueTwoBranches`, or a dashboard.
  - Verification: `$ ! git grep -n 'job="roadmap-service"' docs/CLUSTER.md | grep -E 'page_text_fetches|alternatives_unchecked_items|stalled_items|issue_branches'`
  - Verification: `$ uv run devops docs check`

## 3. Guard the selectors of the job of the Service

Kind: other. Reads: `k8s/devops/monitoring/prometheus-rules-values.yaml`. Changes: none.

- [x] 3.1 Run the census of the rules file. It lists each metric that a selector reads with `job="roadmap-service"`: 7 names after task 1.4, and 11 before it.
  - Verification: `$ uv run python -c 'import re, yaml; d = yaml.safe_load(open("k8s/devops/monitoring/prometheus-rules-values.yaml")); print(sorted({m.group(1) for g in d["serverFiles"]["devops_cli_alerting_rules.yml"]["groups"] for r in g["rules"] for m in re.finditer(r"([A-Za-z_:][A-Za-z0-9_:]*)\{([^}]*)\}", r.get("expr", "")) if re.search(r"\bjob=\"roadmap-service\"", m.group(2))}))'`

## Workflow follow-up

- Pending an agent: after the release that holds this change is deployed, run `uv run devops prometheus query 'count by (__name__, job) (last_over_time({__name__=~"devops_cli_roadmap_stalled_items|devops_cli_roadmap_issue_branches|devops_cli_roadmap_alternatives_unchecked_items|devops_cli_page_text_fetches_total", job=~"roadmap-.+"}[24h]))'` and `uv run devops prometheus query 'max by (rule_group) (prometheus_rule_group_last_duration_seconds{rule_group=~".*roadmap-service-(activity|items)"})'`, and post both results in one comment on #11416. The first result has `roadmap-metrics` for the stalled items, `roadmap-sweep` for the issue branches and the unchecked items, and at least `roadmap-alternatives` and `roadmap-refine` for the page fetches.
