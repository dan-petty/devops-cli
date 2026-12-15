# Proposal: Refine shared Vue/Hummingbird UI to a modern minimalist executive style

## Why
Project Review reports and Vue/Hummingbird GitHub Pages sites currently wrap every KPI, SLO tile, chart, summary block, and collapsible section in bordered rounded cards and render status/delta/navigation items as bright bubbly pills, creating visual clutter (`#10106`).

## What Changes
- Refine `web/src/styles.css` to a modern, minimalist, executive layout: replace boxed cards with open whitespace, hairline horizontal rules, and editorial left-accent summary blocks; replace pill buttons in section nav with a clean horizontal underline nav bar; replace bubbly badges with minimal colored-dot + semantic text indicators and borderless inline deltas.
- Refine `web/src/theme.ts` and `web/src/chartRenderer.ts` to use a curated, restrained executive color palette (slate-blue, forest green, warm ochre, restrained crimson, steel teal, muted indigo) for light and dark themes, crisp `borderRadius: 2` bars, and hairline dashed gridlines.
- Rebuild the shared `assets/ui/devops-ui.{css,iife.js}` bundle so both Project Reviews and Vue/Hummingbird GitHub Pages sites adopt the refreshed aesthetic automatically.

This change fits one pull request.

## Feasibility
Confirmed against `web/src/styles.css`, `web/src/theme.ts`, `web/src/chartRenderer.ts`, and `make web-ui` (Vite 8.4.3 + Tailwind v4 + `@hummingbirdui/hummingbird`).

## Existing Tool Considered
Built directly on `@hummingbirdui/hummingbird` CSS tokens and Tailwind v4 utilities with zero new dependencies; removes redundant boxed card and bubbly badge overrides.
