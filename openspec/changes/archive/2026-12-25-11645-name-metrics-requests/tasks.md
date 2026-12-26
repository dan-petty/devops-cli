# Tasks

## 1. Labels of the metrics command (behavior)

- [x] 1.1 Write the failing test `tests/commands/test_roadmap_metrics_request_labels.py`: two repositories, a fake GitHub, and the labels of each counted request
  - Verification: `$ uv run pytest -n 0 tests/commands/test_roadmap_metrics_request_labels.py`
- [x] 1.2 Enter `request_scope(repo=repo_name, row="metrics")` in `metrics_cmd` of `src/devops_cli/commands/roadmap_jobs.py`
  - Verification: `$ uv run pytest -n 0 tests/commands/test_roadmap_metrics_request_labels.py tests/commands/test_roadmap_sweep_failures.py tests/commands/test_roadmap_sweep_clone.py`
- [x] 1.3 Move the command to the scoped commands of `tests/k8s/test_pod_command_request_scope.py`, and take it out of the commands of `tests/docs/test_cluster_docs_other_requests.py`
  - Verification: `$ uv run pytest -n 0 tests/k8s/test_pod_command_request_scope.py tests/docs/test_cluster_docs_other_requests.py`

## 2. Queries (documents)

- [x] 2.1 Change the queries for `devops_cli_github_requests_total` in `docs/CLUSTER.md` and `k8s/README.md`
  - Verification: `$ ! grep -n 'devops_cli_github_requests_total{job="roadmap-service"' docs/CLUSTER.md k8s/README.md`

## Workflow follow-up

- Pending an agent: after the release that holds this change runs on the cluster, run each changed query and post a result that is not empty on #11645.
