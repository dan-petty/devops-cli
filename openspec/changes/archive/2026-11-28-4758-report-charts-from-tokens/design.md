# Design: #4758 Token-driven report charts

## Dependency Separation
- `pyproject.toml` defines `[project.optional-dependencies] report = ["altair==6.3.0", "vl-convert-python==1.9.0.post1"]`.
- `devops_cli.design.__init__` keeps only token loading (`tokens`, `THEME_MODES`, `SERIES_DASHES`, `REFERENCE_DASH`) and never imports `altair` or `vl_convert`.
- `devops_cli.design.charts` imports `altair` and `vl_convert`.

## Token-to-Vega-Lite Conversion
- Length tokens convert at map time: `<n>rem` -> `n * 16`, `<n>px` -> `n`.
- `vega_config(mode)` derives all colors (`color-bg`, `color-fg`, `color-fg-muted`, `color-border`, `color-border-strong`, `color-data-cat-1..3`, `color-data-seq-1..9`, `color-data-div-1..9`), font family (`font-family-sans`), font sizes (`chart-font-size-tick`, `chart-font-size-label`, `chart-font-size-title`), and stroke widths (`chart-stroke-data`, `chart-stroke-grid`, `chart-stroke-reference`) solely from `tokens(mode)`.
- `register_themes()` registers `devops-light` and `devops-dark` with `alt.theme.register(...)` using `vega_config("light")` and `vega_config("dark")`.

## Rendering and C12 Builders
- `render_svg_pair(chart)` compiles light and dark Vega-Lite specs (applying `vega_config("light")` and `vega_config("dark")`) and calls `vl_convert.vegalite_to_svg(spec)` for each, returning `(light_svg, dark_svg)` without subprocess or network calls.
- Builders follow `docs/DESIGN.md` C4–C12: explicit `strokeDash` from `SERIES_DASHES`/`REFERENCE_DASH`, left-end direct threshold labels inside the plot with 3 px `color-bg` halo (`strokeWidth=3`), sample-size hiding for p95 (`n < 20`) and p99 (`n < 100`) with `"low sample (n=<n>)"`, and stacked bar totals for toil.
