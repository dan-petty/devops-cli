# Change: Apply the design colors to the Grafana dashboards (#4762)

## Why
The Grafana schema (`src/devops_cli/grafana/schema.py`) currently defaults `FieldDefaults.color` to `palette-classic` and `unit` to `"short"`. The dashboard linter (`src/devops_cli/grafana/linter.py`) does not enforce design-token series colors, allowed Grafana semantic color names, allowed field color modes, zero `fillOpacity`, or missing units, leaving all product dashboards in `k8s/devops/dashboards/` with `palette-classic`, legacy named colors, and non-zero fills.

## What Changes
- Update `FieldDefaults` in `src/devops_cli/grafana/schema.py` so `color` defaults to `{"mode": "fixed", "fixedColor": "text"}` and `unit` defaults to `None`; declare `thresholds` on `FieldDefaults` so `lint_dashboard` validates threshold colors too.
- Add design color, mode, `fillOpacity`, and missing-unit checks in `src/devops_cli/grafana/linter.py`, sourcing series hex values from `tokens("light")` (`color-data-cat-1`, `color-data-cat-2`) and semantic names from `devops_cli.design.grafana_color` (`text`, `semi-dark-orange`, `red`).
- Update all product dashboards under `k8s/devops/dashboards/` (`ai-spend.json`, `devops-ai-rag.json`, `devops-cli.json`, `project-metrics.json`, `roadmap-pipeline.json`, `roadmap-service-telemetry.json`) to conform to the design color, mode, and fill rules.
- Add tests covering schema defaults, missing units, foreign colors/modes, 3:1 WCAG contrast on the four Grafana backgrounds (`#ffffff`, `#f4f5f5`, `#181b1f`, `#111217`), and k8s dashboard gate validation.

## Impact
- Affected specs: `grafana-design-colors`
- Affected code: `src/devops_cli/grafana/schema.py`, `src/devops_cli/grafana/linter.py`, `k8s/devops/dashboards/*.json`, `tests/grafana/test_grafana_dashboards.py`

## Feasibility
Confirmed against `src/devops_cli/grafana/schema.py`, `src/devops_cli/grafana/linter.py`, `src/devops_cli/design/__init__.py`, `docs/DESIGN.md`, and `k8s/devops/dashboards/*.json`. Panel title sentence-case and empty-description migration stay deferred to `#7358`.

## Existing Tool Considered
`grafana/dashboard-linter` (Apache-2.0, maintained) lacks hex/rgb allowlists against `tokens-base.json`, `roles.ini [grafana]` color name checks, `palette-classic` detection, and contrast verification. Extending `src/devops_cli/grafana/linter.py` (already executed in `devops ci --check --only k8s`) avoids new dependencies (~45k tokens, 1 hour).
