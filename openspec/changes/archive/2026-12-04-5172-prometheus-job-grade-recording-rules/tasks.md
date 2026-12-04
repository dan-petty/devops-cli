# Tasks

## 1. Behavior

- [x] 1.1 Write failing promtool unit tests in `tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml` and wire `roadmap-job-grades` into `tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py`
- [x] 1.2 Add the `roadmap-job-grades` recording rule group to `k8s/devops/monitoring/prometheus-rules-values.yaml` covering 6h, 24h, and 7d ratio measures, Wilson bounds, point and 30-attempt-gated grades, infrastructure cut share, and per-success resources
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops ci --check --only k8s`

## 2. Documents

- [x] 2.1 Document `roadmap-job-grades` and its recorded series in `k8s/README.md`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops ci --check --only format,lint,docs,k8s`
