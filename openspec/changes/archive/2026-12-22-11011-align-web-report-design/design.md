# Design: Align web report parts with design base

- `web/src/theme.ts` reads every `ChartPalette` field directly from CSS custom properties defined in `tokens-base.css`, `tokens-light.css`, and `tokens-dark.css` with zero literals or `isDark` branches.
- `web/src/styles.css` uses the exact declarations of `src/devops_cli/design/css/report.css` for `.kpi-card`, `.slo-tile`, and `.status-mark`, drops `.status-mark::before`, fixes `@source` paths relative to `web/src/`, and sets `--breakpoint-md: 40rem` and `--breakpoint-lg: 75rem` because CSS media queries cannot read custom properties.
- `tests/design/test_web_theme.py` adds `.kpi-card` and `.slo-tile` to `_COMPONENTS`, allows the two token-matching breakpoint literals, and checks literals, parity, uppercase transforms, `@source` directories, media queries, and built bundle breakpoints.
