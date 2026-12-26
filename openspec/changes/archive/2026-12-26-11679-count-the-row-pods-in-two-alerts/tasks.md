# Tasks

## 1. Behavior: both alerts count the row pods

- [x] 1.1 Write the failing promtool cases: 700 writes of two sweep pods, a burst of the refine and implement pods, and a burst of a workstation for each alert
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k "activity or model_requests"`
- [x] 1.2 Select `job=~"roadmap-.+"` in both rules, and set the floor of the model requests to 1,500
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py`

## 2. Documents

- [x] 2.1 Give the counts of 7 days and the queries over all roadmap jobs in `docs/CLUSTER.md`, and the new floor in `k8s/README.md`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: 7 days after the release that holds this change runs on the cluster, run `uv run devops prometheus query 'max_over_time(ALERTS{alertname=~"RoadmapServiceGitHubWritesHigh|RoadmapServiceModelRequestsHigh", alertstate="firing"}[7d])'` and post the result on #11679. It has no value when neither alert fired.
