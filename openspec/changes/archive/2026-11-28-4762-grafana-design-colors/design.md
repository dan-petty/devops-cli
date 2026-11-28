## Context
`src/devops_cli/design/tokens-base.json` defines `color-data-cat-1` (`#a463f2`) and `color-data-cat-2` (`#e7298a`), which pass 3:1 contrast on all four Grafana backgrounds (`#ffffff`, `#f4f5f5`, `#181b1f`, `#111217`). `src/devops_cli/design/roles.ini` (`[grafana]`) defines the semantic Grafana color names `text`, `semi-dark-orange`, and `red`. `src/devops_cli/grafana/service_dashboard.py` already uses those tokens; `schema.py`, `linter.py`, and the static dashboards in `k8s/devops/dashboards/*.json` still use legacy defaults and colors.

## Goals / Non-Goals
- Goals:
  - Set `FieldDefaults.color` default to `{"mode": "fixed", "fixedColor": "text"}` and `FieldDefaults.unit` default to `None`.
  - Expose and preserve `thresholds` on `FieldDefaults` so parsed dashboards retain threshold steps for linting.
  - Validate panel color modes (`fixed`, `thresholds`, `shades`, `continuous-cividis`), color values (allowed token series hexes and `roles.ini [grafana]` color names), `fillOpacity` (`0`), and required units on `timeseries` / `stat` panels in `linter.py`.
  - Migrate every JSON dashboard in `k8s/devops/dashboards/` (`ai-spend.json`, `devops-ai-rag.json`, `devops-cli.json`, `project-metrics.json`, `roadmap-pipeline.json`, `roadmap-service-telemetry.json`) to pass the updated linter cleanly.
- Non-Goals:
  - Panel title sentence-case or panel description rules (deferred to `#7358`).
  - Cluster `grafana-values.yaml` `default_theme = system` or external `homelab` dashboards (tracked in `dan-petty/homelab#279`).

## Decisions
- **Allowed colors**: Read series hexes dynamically via `tokens("light")["color-data-cat-1"]` / `tokens("light")["color-data-cat-2"]` and semantic Grafana color names via `grafana_color` (`ok`, `warn`, `error`) from `devops_cli.design`.
- **Thresholds & overrides**: Inspect both `defaults.color` / `defaults.thresholds` / `defaults.custom.fillOpacity` and `fieldConfig.overrides` properties (`color`, `thresholds`, `custom.fillOpacity`) plus panel-level `thresholds` / `options` color strings when present.
- **Dashboard migration**: Update all 6 product dashboards in `k8s/devops/dashboards/` consistently: replace `palette-classic` defaults with `{"mode": "fixed", "fixedColor": "text"}` (with series 1 `#a463f2` / series 2 `#e7298a` per-series overrides on multi-series timeseries where applicable), map legacy threshold/color names (`green`/`blue` -> `text`, `yellow`/`orange` -> `semi-dark-orange`, `purple` -> `#a463f2`, `red` -> `red`), and set non-zero `fillOpacity` values to `0`.
