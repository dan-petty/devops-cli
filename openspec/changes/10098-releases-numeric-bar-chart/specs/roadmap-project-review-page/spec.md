## ADDED Requirements

### Requirement: Bar charts with visible numeric values instead of pie or doughnut charts
The project review page SHALL NOT emit `pie` or `doughnut` charts and SHALL render `chart-work-releases` (`Releases by semver bump`) as a `horizontal-bar` chart with numeric axis ticks and bar-end value labels.

#### Scenario: Releases chart uses horizontal-bar with zero pie charts
- **WHEN** `render_review_page()` renders review data holding `git.releases` counts.
- **THEN** Every emitted Chart.js spec has a kind other than `pie` or `doughnut`, and `chart-work-releases` has `kind == "horizontal-bar"` and `valueTitle == "Releases"`.
