# Proposal: #5172

## Why
Roadmap job grades currently require scanning seven days of Loki logs for every dashboard query, and Prometheus holds no series for job result lines, Wilson intervals, point grades, held grades, or per-success resource usage. Adding Prometheus recording rules lets alert tests and history panels query precomputed grade and efficiency series directly once `dan-petty/homelab#293` remote-writes the one-minute input series from Loki.

## What Changes
- Add the `roadmap-job-grades` recording rule group to `serverFiles.devops_cli_alerting_rules.yml` in `k8s/devops/monitoring/prometheus-rules-values.yaml` computing 6h, 24h, and 7d metrics by `(roadmap_job, repo)`:
  - scored attempts (`infra="false"`), total attempts, successes, first-pass attempts, infrastructure cut share, success ratio `p`, and first-pass ratio;
  - Wilson 95% lower and upper bounds (`z = 1.96`);
  - point grades (`100`, `90`, `80`, `70`, `60`, `0`) and minimum-attempt-gated grades (`>= 30`);
  - per-success resources (`tokens`, `seconds`, `cost_usd_micros`, `model_calls`, `gh_requests`).
- Add offline `promtool test rules` fixtures in `tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml` and wire the group into `tests/prometheus/test_k8s_monitoring_alerting.py`.
- Document the recorded job-grade group and series in `k8s/README.md`.

## Capabilities
- `prometheus-job-grades`: Compute job grade, Wilson bounds, ratio measures, infrastructure share, and per-success resources in Prometheus recording rules across 6h, 24h, and 7d windows.

## Impact
- Monitoring rules: `k8s/devops/monitoring/prometheus-rules-values.yaml`.
- Tests and fixtures: `tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml`, `tests/prometheus/test_k8s_monitoring_alerting.py`.
- Docs: `k8s/README.md`.
- Live parity against Loki counts waits on `dan-petty/homelab#293` deployment.

## Feasibility
- Verified `promtool` v3.16.0 is installed on `PATH`, `k8s/devops/monitoring/prometheus-rules-values.yaml` is already loaded by Prometheus without `rule_files` edits, and `tests/prometheus/test_k8s_monitoring_alerting.py` already runs `promtool check rules`, `promtool test rules`, and round budget checks (`MAX_PROMTOOL_ROUNDS = 1_000`).

## Existing Tool Considered
- Uses existing Prometheus recording rules and `promtool` v3.16.0 alongside the homelab Loki ruler remote-write pipeline (`grafana/loki`, `in-use`). No Python runtime code or custom evaluator is built; rules and fixtures follow the existing YAML patterns in `k8s/devops/monitoring/prometheus-rules-values.yaml`.
