# Design

## Decisions
- Add `devops k8s check` (`@dry_run_class("no-external-request")`) under the `k8s` command group using `resolve_environment(k8s_dir)` and requiring `monitoring/dashboards` and `cluster-secrets.toml`.
- Export `sent_series()` from `src/devops_cli/telemetry/instruments.py` over `INSTRUMENTS` and all `CONST_SERVICE_METRIC_*` constants so tests and product checks share one sent-series set.
- Export `failure_class_values()` and `FAILURE_CLASS_VALUES` from `src/devops_cli/roadmap/failure.py` so `tests/prometheus/test_implement_failure_labels.py` and `devops k8s check` share one matcher and taxonomy.
- Extract `promtool_file_for_dashboard()` and Grafana variable helpers into `src/devops_cli/prometheus/dashboard_queries.py`, ship `llm-stack.yaml` and `devops-roadmap-service.yaml` under `src/devops_cli/k8s/dashboard_queries/`, and invoke `run_subprocess(["promtool", "test", "rules", ...])` for each present dashboard.
- Pass `table=load_cluster_secrets_table(env)` explicitly to `check_secret_key_refs(env.root, table=...)` so `--k8s-dir` inspects the selected tree's `cluster-secrets.toml` rather than calling `resolve_environment()` without `--k8s-dir`.

## Rejected alternatives
- Importing test constants (`SENT_SERIES`, `CLASSES`, `promtool_file`) from `tests/`: rejected because product modules must never import tests.
- Stopping on the first check that finds an error: rejected because users need all findings reported in one pass.
