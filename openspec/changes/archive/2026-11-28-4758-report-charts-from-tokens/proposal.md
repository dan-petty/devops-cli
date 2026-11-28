# Proposal: #4758 Render report charts from the design tokens

## Why
Project review reports (#4720) need static light/dark SVG figures (burn rate, error budget, golden signals, toil) built directly from `devops_cli.design` tokens without hard-coded colors or sizes, while keeping `devops_cli.design` importable without heavy chart dependencies.

## What Changes
- Add the optional `report` extra (`altair==6.3.0`, `vl-convert-python==1.9.0.post1`) to `pyproject.toml` and update `uv.lock`.
- Add `src/devops_cli/design/charts.py` exporting `vega_config(mode)`, `register_themes()`, `render_svg_pair(chart)`, and the C12/C8/C9 report builders (`burn_rate_chart`, `error_budget_chart`, `golden_signal_charts`, `latency_chart`, `traffic_chart`, `errors_chart`, `saturation_chart`, `toil_chart`) using `tokens(mode)`, `SERIES_DASHES`, and `REFERENCE_DASH`.
- Add unit tests in `tests/design/test_charts.py` covering token-derived Vega-Lite config, registered Altair themes, XML/SVG rendering via `vl_convert.vegalite_to_svg`, SVG hex/font-size validation, left-end haloed threshold labels, sample-size gates, and base-package import isolation without `altair`/`vl_convert`.

## Capabilities
- `design-report-charts`: Optional `report` extra, token-driven Altair/Vega-Lite configuration, C12 SRE report chart builders, and light/dark SVG pair rendering.

## Impact
- `pyproject.toml`, `uv.lock`
- `src/devops_cli/design/charts.py`
- `tests/design/test_charts.py`

## Feasibility
Confirmed against `origin/main` and PyPI: `altair==6.3.0` and `vl-convert-python==1.9.0.post1` resolve cleanly on Python >=3.14; `devops_cli.design` already exposes `tokens(mode)`, `SERIES_DASHES`, and `REFERENCE_DASH`.

## Existing Tool Considered
Adopts `vega/altair` (`6.3.0`) + `vl-convert-python` (`1.9.0.post1`) as chosen in the issue alternatives check (~120k tokens saved over building an SVG/scale engine from scratch).
