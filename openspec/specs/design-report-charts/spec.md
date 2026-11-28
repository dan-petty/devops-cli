# design-report-charts Specification

## Purpose

Provide token-driven Altair / Vega-Lite themes, C4–C12 SRE figure builders, and pure light/dark SVG pair rendering for reports behind the optional `report` extra (#4758).

## Requirements

### Requirement: Optional report extra
`pyproject.toml` SHALL define an optional extra `report` pinning `altair==6.3.0` and `vl-convert-python` while keeping base `devops_cli.design` free of `altair` and `vl_convert` imports.

#### Scenario: Base package imports without the extra
- **WHEN** `altair` and `vl_convert` are blocked from import and `devops_cli.design` is imported
- **THEN** `tokens("light")` succeeds and neither `altair` nor `vl_convert` is loaded into `sys.modules`.

### Requirement: Token-driven Vega-Lite configuration and themes
`devops_cli.design.charts.vega_config(mode)` SHALL derive every color, font, size, stroke width, and palette range from `tokens(mode)`, and `alt.theme.register` SHALL expose `devops-light` and `devops-dark`.

#### Scenario: Config values and registered themes match tokens
- **WHEN** `vega_config("light")` and `vega_config("dark")` are inspected and `devops-light` / `devops-dark` are enabled
- **THEN** every color matches `color-*`, every font size is at least `12`, sequential/diverging ranges use the 9 `color-data-seq-*` / `color-data-div-*` tokens with dark sequential reversed, and category range uses `color-data-cat-1..3`.

### Requirement: Static SVG pair rendering via vl-convert
`render_svg_pair(chart)` SHALL convert light and dark specs via `vl_convert.vegalite_to_svg` without subprocess or network calls and preserve `<text>` elements whose colors and font sizes come from theme tokens.

#### Scenario: Rendered SVGs keep text and token colors
- **WHEN** `render_svg_pair` renders the burn-rate chart
- **THEN** both SVGs parse as XML, include `<text>` elements, contain no `<image>`, use only theme token hex colors (`none`/`transparent` excepted), and use font sizes `>= 12`.

### Requirement: C12 SRE figure builders with left-end labels and sample-size gates
`devops_cli.design.charts` SHALL provide burn-rate, error-budget, golden-signal (latency, traffic, errors, saturation), and toil builders adhering to C4–C12 rules, haloed left-end reference labels, and `n < 20` / `n < 100` sample-size suppression.

#### Scenario: Sample-size gate and C12 properties hold
- **WHEN** Latency charts are built for `n = 10`, `n = 50`, and `n = 150`
- **THEN** `n = 10` shows `p50` plus `"low sample"` with `"10"`, `n = 50` shows `p50` and `p95` plus `"low sample"` with `"50"`, and `n = 150` draws `p99`.
