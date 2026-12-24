# Tasks

## 1. Behavior: read web searches of every roadmap job

- [ ] 1.1 Add the failing promtool cases. In `tests/fixtures/prometheus_rules/roadmap_service_activity_hourly_tests.yaml`, add a case with `devops_cli_web_searches_total` only for `job="roadmap-alternatives"` over 150 hours and a case with it only for `job="roadmap-refine"` over 150 hours; each case also has `devops_cli_roadmap_alternatives_unchecked_items` at 2 for `example/app` and asserts that `RoadmapServiceAlternativesNotSearching` stays quiet at 150h. Keep the existing cases that assert the alert fires with no search series and with searches of the job `devops-cli` only. In `tests/fixtures/prometheus_rules/roadmap_service_activity_tests.yaml`, add a case with a `devops_cli_web_searches_total` series of `job="roadmap-refine"`, `backend="firecrawl"` and `result="429"` whose first sample is 1 at 30m, and assert that `RoadmapServiceWebSearchRefused` fires at 40m with the `backend` and `result` labels and stays quiet at 125m.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` (the new cases fail before task 1.2)
- [ ] 1.2 Change the `job` matcher in `RoadmapServiceWebSearchRefused` (`k8s/devops/monitoring/prometheus-rules-values.yaml:496-505`) and in `RoadmapServiceAlternativesNotSearching` (`k8s/devops/monitoring/prometheus-rules-values.yaml:516-527`) from `job=~"roadmap-service|roadmap-stage"` and `job="roadmap-service"` to `job=~"roadmap-service|roadmap-.+"` in each of the three selectors of each expression. Correct the comments above both rules to say that the Service and each `roadmap-` Job search.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
- [ ] 1.3 Run the alert rule linter over the edited values file.
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --all-files`

## 2. Documents: name every roadmap job in the web search alert rows

- [ ] 2.1 Update the `RoadmapServiceWebSearchRefused` and `RoadmapServiceAlternativesNotSearching` rows in `docs/CLUSTER.md` (`:189-190`) and in `k8s/README.md` (`:384-385`). Say that each rule counts the job `roadmap-service` and each `roadmap-` Job, including `roadmap-alternatives` and `roadmap-refine`. Write in ASD-STE100.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Archive the change after every task is ticked: `uv run devops openspec archive 11323-read-web-searches-of-every-roadmap`.
- Pending an agent: after the release and the Argo CD sync that loads this values file, run `uv run devops prometheus query 'max by (job) (last_over_time(devops_cli_web_searches_total{job=~"roadmap-service|roadmap-.+"}[3d]))' --format json` and post in one comment on #11323 the job labels in the result; the result shall include `roadmap-alternatives` and `roadmap-refine`.
