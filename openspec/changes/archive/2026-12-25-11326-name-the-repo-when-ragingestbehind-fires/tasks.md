# Tasks

## 1. Behavior: read the freshness series over a one-hour lookback

- [x] 1.1 Add the promtool cases of #11326 to `tests/fixtures/prometheus_rules/rag_ingest_tests.yaml` and update its header comment (`:1-5`) to say that the rule reads the series over the last hour. Add these cases:
  - `A stale series with a success within the limit stays quiet`: input series `devops_cli_rag_ingest_last_success_timestamp_seconds{repo="example/devops-cli"}` with `values: '0 60 120 180 270 stale'`, so its last sample at 4m holds the value 270 and the evaluation at 10m is 330 seconds after the last success; assert `RagIngestBehind` gives no alert at `eval_time: 10m`.
  - `A stale series with a late success fires for its repository`: input series with `values: '500x15'`, so its last sample at 14m holds the value 500 and the evaluation at 20m is 700 seconds after the last success; assert that `RagIngestBehind` fires at `eval_time: 20m` with the labels `severity: warning` and `repo: example/devops-cli`, the summary `RAG index for repository example/devops-cli is behind` and the description `No RAG ingestion run succeeded for repository example/devops-cli in the last two schedule periods (k8s/README.md, Alerting).`
  - `Samples older than the lookback fire with no repository`: input series with `values: '4000x2'`, so its samples end at 1m; assert that `RagIngestBehind` fires at `eval_time: 70m` with the label `severity: warning` alone and the description of task 1.2.
  - In the existing case `No freshness series fires RagIngestBehind with no repository` (`:12-23`), keep the labels and change `exp_annotations.description` to `Prometheus has no sample of devops_cli_rag_ingest_last_success_timestamp_seconds in the last hour, so no RAG ingestion run reported a success (k8s/README.md, Alerting).`
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` (the two new cases with a series and the changed description fail before task 1.2)
- [x] 1.2 Change the expression of `RagIngestBehind` in `k8s/devops/monitoring/prometheus-rules-values.yaml` (`:812-821`) to read the series with `last_over_time(...[1h])` in both parts:
  `time() - max by (repo) (last_over_time(devops_cli_rag_ingest_last_success_timestamp_seconds[1h])) > 360` and `or absent(last_over_time(devops_cli_rag_ingest_last_success_timestamp_seconds[1h]))`. Change the `else` branch of its description to `Prometheus has no sample of devops_cli_rag_ingest_last_success_timestamp_seconds in the last hour, so no RAG ingestion run reported a success`. Correct the comment above the group (`:807-809`) to say that the rule reads the series over one hour, so a late repository keeps its `repo` label when its series is stale, and that the `absent()` part fires only when the last hour holds no sample.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
- [x] 1.3 Run the alert rule linter over the edited values file.
  - Verification: `$ uv run pre-commit run pint --hook-stage manual --all-files`

## 2. Documents: name the lookback window in the RagIngestBehind row

- [x] 2.1 Update the `RagIngestBehind` row of the Alerting table in `k8s/README.md` (`:317`). Say that the rule reads `devops_cli_rag_ingest_last_success_timestamp_seconds` over the last hour, so the alert names the repository whose last success is older than two schedule periods (360s) also when its series is stale, and that the alert has no `repo` label when Prometheus has no sample of the series in the last hour. Write in ASD-STE100.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Archive the change after every task is ticked: `uv run devops openspec archive 11326-name-the-repo-when-ragingestbehind-fires`.
- Pending an agent: after the release and the Argo CD sync that loads this values file, run `uv run devops prometheus query 'time() - max by (repo) (last_over_time(devops_cli_rag_ingest_last_success_timestamp_seconds[1h]))' --format json` and post in one comment on #11326 the seconds since the last success of each repository; each value shall be under 360, and each series of the result shall carry its `repo` label.
