# Tasks

## 1. Behavior

- [x] 1.1 Add a promtool case with health checks to each gateway SLO case file, and see it fail
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py -k promtool_accepts`
- [x] 1.2 Add the matcher to the two Sloth specs and render the rules
  - Verification: `$ uv run python -m devops_cli.prometheus.slo_render --write`

## 2. Documents

- [x] 2.1 Say in the SLO table of `k8s/README.md` that health checks do not count
  - Verification: `$ uv run devops docs check`
