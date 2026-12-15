# Design: Modern minimalist executive UI refresh

## Decisions
1. **Whitespace and hairlines over boxes**: Remove outer `.card` borders and shadows from `.kpi-card`, `.slo-tile`, `.chart-card`, `.coverage-details`, and `.report-summary`. Use `1px solid var(--border-color-subtle)` top/bottom hairline dividers and subtle tonal washes so data and typography carry the visual hierarchy.
2. **Minimal dot + text status markers**: Replace saturated pill badges on `.status-mark`, `.delta-*`, and `.label-pill` with a crisp 6 px semantic status dot + muted executive text color and borderless inline deltas so OK/Warn/Fail remain immediately scannable without bubbly visual noise.
3. **Curated executive chart palette**: Replace bright neon defaults in `web/src/theme.ts` with desaturated, high-contrast executive hues tuned independently for light and dark themes, paired with `borderRadius: 2` bars and hairline gridlines in `web/src/chartRenderer.ts`.
4. **Shared bundle propagation**: Because both Project Reviews and Vue/Hummingbird GitHub Pages sites load `devops-ui.{css,iife.js}`, updating the shared bundle upgrades every generated report and docs site consistently.

## Rejected Alternatives
- **Per-template inline CSS overrides**: Rejected because it would diverge Project Reviews from GitHub Pages docs sites and violate the single shared design system in ADR 0075.
