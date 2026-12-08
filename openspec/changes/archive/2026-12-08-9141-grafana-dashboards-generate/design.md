# Design

## Decisions

- **Promote `grafana-foundation-sdk==0.0.22` to runtime dependencies**: The package is pure Python with zero transitive dependencies, so moving it to `[project] dependencies` lets any installed `devops-cli` run `devops grafana dashboards generate` without `--group dev`.
- **Reuse `SLO_WINDOW_DAYS`, `SLO_BURN_RATE_ROWS`, and `SLO_MIN_EVENTS` from `devops_cli.prometheus.slo_rules`**: Keeps the `google-28d` burn-rate thresholds (`13.44x`, `5.6x`, `2.8x`, `0.93x`), short/long windows, severities, and 20-event low-sample guard single-sourced.
- **Refuse `burn_rate_alerts = true` with `variables = true` or `slo_window_days != 28`**: Prometheus alerting rules cannot read Grafana dashboard variables, and `SLO_BURN_RATE_ROWS` is calibrated for 28 days.
- **Lint generated JSON inside `dashboards generate`**: Every write or `--check` runs `lint_dashboard_files` so invalid generated dashboards fail immediately in local runs and CI.

## Rejected alternatives

- **Keep `grafana-foundation-sdk` as an optional extra (`devops-cli[dashboards]`)**: Rejected because service repos and CI pipelines already install `devops-cli` once and the SDK adds zero transitive dependencies.
- **Separate alert generator command**: Rejected because emitting `<safe_uid>_burn_rate_alerts` inside `<uid>-rules.yaml` keeps one spec file (`dashboard.toml`) and one drift check (`--check`).
