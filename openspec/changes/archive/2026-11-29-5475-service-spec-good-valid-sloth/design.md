# Design

## Decisions
- **Paired `good_events` / `valid_events` with `{{.window}}` substitution**: Setting both `good_events` and `valid_events` replaces the default Traefik request queries (`error_ratio`, `sli`, `budget_left`, `burn_rate`, and default `traffic`), substituting any `{{.window}}` placeholder with the panel or recording-rule window (`1h`, `6h`, `slo_window_days`d, `$__rate_interval`). Setting only one of the two fails validation.
- **Single-source `sloth_spec` loading via `slo_rules.load_slo_spec`**: Reuse Sloth spec parsing in `src/devops_cli/prometheus/slo_rules.py` (which has no Grafana Foundation SDK dependency, preserving `test_each_command_module_imports_without_the_grafana_sdk`) so `ServiceSpec` converts `objective` percentage to a `(0, 1)` ratio and sets `slo_window_days` to `SLO_WINDOW_DAYS` (or optional window if present). Resolve relative `sloth_spec` paths against the `services.toml` parent directory when loaded via `load_specs`, else as given.
- **Explicit conflict check with `model_fields_set`**: Reject setting `sloth_spec` together with `slo_target` or `slo_window_days`, naming the conflicting field(s) in the error message.

## Rejected alternatives
- **Replacing `requests` and `errors` in place**: Breaks existing Traefik ingress service specs (`devops-roadmap-service`).
- **Allowing `slo_target` alongside `sloth_spec`**: Creates two copies that can drift out of sync.
- **Adding environment `services.toml` / `catalog.toml` entries in this repo**: Out of scope per 2026-11-26 infra move (`dan-petty/homelab#301`).
