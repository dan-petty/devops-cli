# Tasks: Collapse duplicate series in runner-jobs-duration SLO

- [x] Add duplicate-series `promtool` test cases to `tests/fixtures/prometheus_rules/slo_runner_jobs_duration_tests.yaml` and verify they fail before the fix.
- [x] Update `error_query` and `total_query` in `k8s/devops/monitoring/slos/runner-jobs-duration.yaml` with `max by (job_name) (...)`.
- [x] Re-render `k8s/devops/monitoring/prometheus-rules-values.yaml` using `src/devops_cli/prometheus/slo_rules.py`.
- [x] Run `tests/prometheus/test_k8s_monitoring_alerting.py`, `devops ci --check`, and `devops ci fail-to-pass --base origin/main`.
