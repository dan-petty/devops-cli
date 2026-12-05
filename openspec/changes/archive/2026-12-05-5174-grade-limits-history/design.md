# Design

## Decisions
- Record 28-day attempts, successes, success ratio (`p̄`), readiness (`devops_cli:job_baseline_ready:bool`, true when `>= 100` attempts in 28d and oldest 24h offset `27d1m` has attempts), binomial lower limit (`clamp_min(p̄ - 3 * sqrt(p̄ * (1 - p̄) / n), 0)`), and per-success 1m/7d-median/28d-median/28d-p90 efficiency series in the existing `roadmap-job-grades` Prometheus group (`k8s/devops/monitoring/prometheus-rules-values.yaml`).
- Record per-success sample ratios (`ratio1m`) only when `count1m > 0`, so `quantile_over_time` evaluates over active completion steps rather than repeating 24-hour flat steps across the 7-day and 28-day windows.
- Share one `PrometheusClient` baseline reader (`read_prometheus_baselines`) in `src/devops_cli/roadmap/job_grade_report.py` for both `grade_report` and `grade-check`, falling back to fixed 25% efficiency thresholds with no `under its own normal` signal during cold start or when no Prometheus URL is configured.
- Allow Prometheus TCP 9090 egress in `k8s/devops/networkpolicy-grade-check.yaml` alongside existing Loki TCP 3100 egress.

## Rejected alternatives
- Python SPC library (`pyspc`): Rejected because `pyspc` has not been maintained for years and `prometheus/prometheus` is already deployed (`k8s/devops/monitoring/prometheus-rules-values.yaml:733`).
- Keeping `_baseline_medians` inside `src/devops_cli/roadmap/steps/grade_check.py:567`: Rejected because computing a separate 4-week Loki baseline duplicates storage scans across two sources (`#5173` vs `#5174`) and conflicts with the requirement that `grade-check` reads recorded series from Prometheus.
- Using `[28d]` with `offset 7d`: Rejected because `28d + 7d = 35d`, which exceeds the 30-day Prometheus and Loki retention window documented in `#5174`.
