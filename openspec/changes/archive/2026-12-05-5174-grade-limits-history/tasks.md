# Tasks

## 1. Behavior

- [x] 1.1 Write failing promtool rule unit tests and Python tests for 28-day baselines, binomial limits, cold start, grade report signals, and Prometheus-backed `grade-check`
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k roadmap_job_grades`
- [x] 1.2 Implement `roadmap-job-grades` 28-day recording rules and signals in `k8s/devops/monitoring/prometheus-rules-values.yaml`
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k roadmap_job_grades`
- [x] 1.3 Implement Prometheus baseline reader, grade report signals, cold-start fallback, and `grade-check` read path without Loki baseline computation
  - Verification: `$ uv run pytest tests/roadmap/test_job_grade_report.py tests/roadmap/test_job_grade_report_history.py tests/roadmap/steps/test_roadmap_step_grade_check.py tests/commands/test_roadmap_eval_grades.py`

## 2. Manifests and Documents

- [x] 2.1 Add Prometheus egress rule to `k8s/devops/networkpolicy-grade-check.yaml` and update documentation and CLI reference
  - Verification: `$ uv run devops docs check`

Pending a person: verify the live efficiency signal against 28 days of result lines after the baseline is ready.
Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
