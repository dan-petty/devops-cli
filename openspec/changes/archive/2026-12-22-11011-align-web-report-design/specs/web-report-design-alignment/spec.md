# web-report-design-alignment Specification

## Purpose

Keep the shared web UI theme, styles, and built bundle aligned with the design tokens and shared report stylesheet.

## ADDED Requirements

### Requirement: No color literal in theme.ts
`web/src/theme.ts` SHALL contain no color literal and SHALL read all chart palette colors from design token CSS variables.

#### Scenario: Chart palette reads design tokens
- **WHEN** `tests/design/test_web_theme.py` inspects `web/src/theme.ts`
- **THEN** the file contains no hex, rgb, rgba, hsl, or hsla literal and every referenced CSS variable is defined in the design tokens.

### Requirement: Tiles, status mark, casing, sources, and breakpoints align with the design base
`web/src/styles.css` and the built bundle SHALL match `report.css` for `.kpi-card`, `.slo-tile`, and `.status-mark` without `.status-mark::before`, contain no `text-transform: uppercase`, resolve every `@source` path, and use token breakpoints `40rem` and `75rem`.

#### Scenario: Web theme checks pass
- **WHEN** `tests/design/test_web_theme.py` runs against `web/src/styles.css`, `report.css`, and the built bundle
- **THEN** all alignment tests pass, including allowing literal `--breakpoint-md: 40rem` and `--breakpoint-lg: 75rem`.
