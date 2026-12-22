# Proposal: Align web report parts with design base

## Problem

Issue #11011 identifies six parts of the shared web UI bundle that did not follow the design base after #10919:

1. `web/src/theme.ts` contained color literals instead of reading chart colors from design tokens.
2. `.kpi-card` and `.slo-tile` differed between `web/src/styles.css` and `src/devops_cli/design/css/report.css`.
3. `.status-mark::before` drew a dot alongside the SVG icon.
4. `web/src/styles.css` set `text-transform: uppercase` on tile labels and table headers.
5. `@source` paths in `web/src/styles.css` did not resolve relative to `web/src/`.
6. Tailwind breakpoints (`48rem`, `64rem`) and media queries (`640px`, `1024px`) did not match the token breakpoints (`40rem`, `75rem`).

## Change

- Replace all literal colors in `web/src/theme.ts` with `getComputedStyle(document.documentElement)` reads of design token variables.
- Fix the three `@source` paths in `web/src/styles.css`, set `--breakpoint-md: 40rem` and `--breakpoint-lg: 75rem`, update `@media` widths to `40rem` and `75rem`, match `.kpi-card`, `.slo-tile`, and `.status-mark` to `src/devops_cli/design/css/report.css`, remove `.status-mark::before`, and remove all `text-transform: uppercase` declarations.
- Rebuild `src/devops_cli/roadmap/project_review/assets/ui/devops-ui.css` and `devops-ui.iife.js`.
- Expand `tests/design/test_web_theme.py` to enforce all six properties and allow the two literal breakpoint values matching the design tokens.
