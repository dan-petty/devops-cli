## Why

`src/devops_cli/prometheus/slo_rules.py` maintained a custom Python multi-window multi-burn-rate generator for the four Sloth `prometheus/v1` specs in `k8s/devops/monitoring/slos/`. `sloth` v0.16.0 is now shipped in `ghcr.io/dan-petty/devtools`, so the project can replace the custom generator with `sloth generate` (rule 3: use an open tool before you build).

## What Changes

- Replace `src/devops_cli/prometheus/slo_rules.py` with three focused modules:
  - `src/devops_cli/prometheus/slo_specs.py` (reads Sloth `prometheus/v1` specs and exposes Sloth v0.16.0 recorded series names)
  - `src/devops_cli/prometheus/slo_burn_rates.py` (burn-rate reference table constants)
  - `src/devops_cli/prometheus/slo_render.py` (invokes `sloth generate --default-slo-period 28d` via `run_subprocess` and splices the 12 `sloth-slo-*` groups into `k8s/devops/monitoring/prometheus-rules-values.yaml`)
- Wire `sloth` into `.devcontainer/Dockerfile`, `.github/workflows/ci.yml` (`Static Analysis`), `src/devops_cli/roadmap/runner_tools.py` (`RUNNER_TOOLS`), and `.pre-commit-config.yaml` (`id: sloth-render`, manual stage).
- Re-render `k8s/devops/monitoring/prometheus-rules-values.yaml` with `sloth generate`, update `k8s/devops/dashboards/roadmap-pipeline.json` and `tests/fixtures/dashboard_queries/roadmap-pipeline.yaml` to select `sloth_service` and `sloth_slo`, update the four SLO promtool test fixtures, and update `k8s/README.md` and `docs/guidelines/sre.md`.

## Capabilities

### Modified Capabilities

- `product-monitoring-content`: SLO rule groups are rendered by `sloth generate` via `devops_cli.prometheus.slo_render` (`sloth-render` pre-commit hook) rather than the custom Python generator and custom 20-event guard.
- `roadmap-pipeline-dashboard`: SLO panels select `sloth_service` and `sloth_slo` labels emitted by Sloth v0.16.0.

## Impact

- Closes #7504.
- Removes `src/devops_cli/prometheus/slo_rules.py` and updates all callers and tests.
