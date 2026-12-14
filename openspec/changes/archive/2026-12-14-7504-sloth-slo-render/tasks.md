## 1. Replace custom SLO generator with Sloth renderer

- [x] 1.1 Create `src/devops_cli/prometheus/slo_specs.py`, `src/devops_cli/prometheus/slo_burn_rates.py`, and `src/devops_cli/prometheus/slo_render.py`, and delete `src/devops_cli/prometheus/slo_rules.py`.
- [x] 1.2 Update all callers and tests to import from `slo_specs`, `slo_burn_rates`, and `slo_render`.
- [x] 1.3 Wire `sloth` into `.devcontainer/Dockerfile`, `.github/workflows/ci.yml`, `src/devops_cli/roadmap/runner_tools.py`, and `.pre-commit-config.yaml` (`sloth-render`).

## 2. Re-render rules, dashboards, docs, and tests

- [x] 2.1 Render `k8s/devops/monitoring/prometheus-rules-values.yaml` with `sloth generate` and verify `sloth-render` and `pint` hooks pass.
- [x] 2.2 Update `k8s/devops/dashboards/roadmap-pipeline.json` and `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml` to use `sloth_service` and `sloth_slo`.
- [x] 2.3 Update the four SLO promtool test fixtures, `tests/prometheus/test_k8s_monitoring_alerting.py`, `k8s/README.md`, and `docs/guidelines/sre.md`.
