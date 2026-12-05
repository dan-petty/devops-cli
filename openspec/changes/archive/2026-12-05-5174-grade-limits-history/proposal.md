# Proposal: #5174

## Why
Fixed workflow grade floors (`0.90` down to `0.60`) and the fixed 25% efficiency rise threshold of `#5173` do not reflect each workflow's own performance history. A workflow that normally holds `0.95` and drops to `0.82` stays at grade `80` with no history-based signal, and a 25% rise threshold can be too loose or too tight across jobs (#5174).

## What Changes
- Add 28-day baseline recording rules, binomial p-chart lower limits, cold-start readiness gates (`>= 28` days and `>= 100` attempts), and 28-day median/p90 plus 7-day median per-success efficiency rules and signals in `k8s/devops/monitoring/prometheus-rules-values.yaml`.
- Update `devops roadmap eval grades` (`job_grade_report.py` and `commands/roadmap_eval_grades.py`) to read recorded Prometheus baseline limits and efficiency signals, add `--prometheus-url`, show `under its own normal` and `efficiency` signals alongside unchanged owner floor grades, and fall back to fixed child-8 thresholds on cold start.
- Update `devops roadmap step grade-check` (`steps/grade_check.py` and `commands/roadmap_step_grade_check.py`) to read recorded limits and efficiency signals from Prometheus without computing its own 4-week Loki baseline, add `--prometheus-url`, update `k8s/devops/networkpolicy-grade-check.yaml` for Prometheus egress, and update docs and CLI reference.

## Capabilities
- `roadmap-job-grades`

## Impact
- Prometheus rule group `roadmap-job-grades` records 28-day baseline series inside the 30-day retention window.
- `devops roadmap eval grades` and `devops roadmap step grade-check` report `under its own normal` and `efficiency` signals while keeping owner floor grades as policy.
- `grade-check` stops running its own 4-week Loki baseline queries and relies on recorded Prometheus series.

## Feasibility
Confirmed against the workspace: `/usr/local/bin/promtool` (`version 3.16.0`) is installed, `k8s/devops/monitoring/prometheus-rules-values.yaml` already defines the `roadmap-job-grades` group consuming 1-minute remote-write series, `src/devops_cli/prometheus/client.py` provides `PrometheusClient`, and `src/devops_cli/roadmap/steps/grade_check.py` currently holds the temporary `_baseline_medians` Loki loop from `#5173`.

## Existing Tool Considered
In-use tool: `prometheus/prometheus` (`https://github.com/prometheus/prometheus`, Apache-2.0, actively maintained). Prometheus recording rules and `promtool test rules` compute and verify the 28-day baseline, binomial p-chart lower limit, and median/p90 efficiency targets; no maintained Python SPC library exists in use. Internal code removed: `_baseline_medians` in `src/devops_cli/roadmap/steps/grade_check.py`.
