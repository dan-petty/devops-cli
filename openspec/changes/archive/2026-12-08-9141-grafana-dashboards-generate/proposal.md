# Proposal: #9141

## Why

Service repositories currently invoke `python -m devops_cli.grafana.service_dashboard` because `grafana-foundation-sdk` sits in the dev dependency group and no `devops grafana dashboards generate` CLI command exists. In addition, `ServiceSpec.slo_window_days` defaults to `30`, which conflicts with the 28-day `google-28d` SLO standard in `docs/guidelines/sre.md` and `devops_cli.prometheus.slo_rules`, and the generator emits recording rules without optional multiwindow burn-rate alerts.

## What Changes

1. Promote `grafana-foundation-sdk==0.0.22` (pure Python, zero transitive dependencies) from `[dependency-groups] dev` to `[project] dependencies` in `pyproject.toml` and remove its `deptry` dev-only exception.
2. Add `devops grafana dashboards generate [--check] <spec_file>` in `src/devops_cli/commands/grafana.py` to generate `<uid>.json` and `<uid>-rules.yaml`, lint every generated dashboard JSON, and fail on drift when `--check` is passed.
3. Change `ServiceSpec.slo_window_days` default from `30` to `28` (`SLO_WINDOW_DAYS`).
4. Add optional `burn_rate_alerts: bool = False` and `runbook_url: str = ""` to `ServiceSpec` to append a `google-28d` multiwindow burn-rate alert group (`<safe_uid>_burn_rate_alerts`) with 20-event low-sample guards to `<uid>-rules.yaml`.

## Capabilities

- First-class CLI command `devops grafana dashboards generate [--check] <spec_file>` for service repositories and CI drift gates.
- Default 28-day SLO rolling window aligned with `google-28d` and `slo_rules.py`.
- Optional multiwindow burn-rate alerts generated directly alongside SLO recording rules.

## Impact

- Runtime dependency set gains `grafana-foundation-sdk==0.0.22` (0 transitive dependencies).
- Existing `[[service]]` specs that omit `slo_window_days` now default to `28` days instead of `30`; specs that explicitly set `slo_window_days = 30` keep their configured window until migrated.
- `docs/CLI_REFERENCE.md`, `docs/commands/grafana.md`, and `docs/DESIGN.md` document the new CLI subcommand and 28-day default.

## Feasibility

Verified locally: `grafana-foundation-sdk==0.0.22` has zero transitive dependencies in `uv.lock`; `devops_cli.prometheus.slo_rules` already defines `SLO_WINDOW_DAYS = 28`, `SLO_BURN_RATE_ROWS`, and `SLO_MIN_EVENTS = 20`; generated recording and alert YAML passes `promtool check rules` (7 rules found).

## Existing Tool Considered

Considered Sloth (`sloth-slo/sloth`) and `grafana-foundation-sdk` directly. `devops-cli` already builds dashboards with `grafana-foundation-sdk==0.0.22` and reuses `devops_cli.prometheus.slo_rules` constants; wrapping the existing builder behind `devops grafana dashboards generate` avoids introducing another binary into service CI while keeping dashboard JSON and Prometheus rules generated from one `dashboard.toml` file.
