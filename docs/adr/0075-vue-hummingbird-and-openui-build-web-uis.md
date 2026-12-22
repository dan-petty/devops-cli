---
status: accepted
date: 2026-12-14
decision-makers: [owner]
issue: 10090
amends: ["0024"]
kind: tool
body-hash: da8868229b05915c2c81908beecf3cbb6c6c7e13677ced783623305d27620573
---

# Vue, Hummingbird, and OpenUI build web UIs

## Context and Problem Statement

`devops-cli` serves static HTML project reviews and content-store directory pages from the cluster files host under strict `Content-Security-Policy` (`script-src 'self'`, no `'unsafe-eval'`, no external origins) and offline `file://` rebuilds. Hand-maintained Jinja2 HTML fragments, custom vanilla scripts, and bespoke report CSS tokens are costly to maintain and produce inconsistent typography and interactivity across web surfaces. The owner decided to standardize all web UI work on Vue 3, Hummingbird (`@hummingbirdui/hummingbird`), and OpenUI (`@openuidev/vue-lang`).

## Decision Drivers

- One open-source, MIT-licensed component and generative-UI stack across all `devops-cli` web UIs.
- Strict CSP (`script-src 'self'`, zero `eval` or `new Function`) and offline `file://` compatibility with no external CDN requests.
- Accessible semantic HTML fallback alongside interactive client hydration, filtering, tabs, theme switching, and Chart.js visualizations.
- Small shared assets published once per bucket under `assets/ui/` and deduplicated by SHA-256.

## Considered Options

- **Vue 3, Hummingbird (`@hummingbirdui/hummingbird` on Tailwind CSS v4 default theme), OpenUI (`@openuidev/vue-lang` + `zod`), and Vite IIFE bundling**: chosen.
- **Hand-written Jinja2 HTML with custom DTCG report CSS tokens and vanilla JavaScript**: rejected, because maintaining custom CSS tokens and ad-hoc DOM scripts duplicates component systems and degrades readability.
- **React with `@openuidev/react-ui` and Tailwind CSS**: rejected, because the owner standardized project web UIs on Vue 3 and Hummingbird.
- **SvelteKit or Astro static site generation**: rejected, because each report rebuild runs offline inside Python without requiring Node at runtime.

## Decision Outcome

Chosen option: "Vue 3, Hummingbird (`@hummingbirdui/hummingbird` on Tailwind CSS v4 default theme), OpenUI (`@openuidev/vue-lang` + `zod`), and Vite IIFE bundling", because it combines a standard Vue 3 component runtime, Hummingbird's Tailwind CSS v4 default theme and components, and OpenUI's Zod-typed Vue generative-UI library (`createLibrary`, `defineComponent`, `Renderer`) in a single CSP-safe, `file://`-safe IIFE bundle built at development time (`make web-ui`).

This record amends [ADR 0024](0024-the-project-owns-its-design-tokens-in-the-dtcg-format-and-style-dictionary-builds-them.md): HTML reports and content-store index pages adopt Hummingbird's default Tailwind CSS v4 theme and retire custom DTCG report CSS tokens, while ADR 0024 tokens remain in force for Grafana dashboards, the docs site, and hosted service CSS.

### Consequences

- Good, because all web UI surfaces share one Vue 3 + Hummingbird + OpenUI library compiled into cached shared bucket assets (`assets/ui/devops-ui.css` and `assets/ui/devops-ui.iife.js`) alongside external `chart.umd.min.js`.
- Good, because the Vite IIFE build emits zero `eval` or `new Function` calls, works over both `https://` (`script-src 'self'`) and offline `file://`, and keeps each packaged asset under 500 KiB.
- Bad, because web UI changes require running `make web-ui` with Node.js to rebuild the committed bundle in `src/devops_cli/roadmap/project_review/assets/ui/`.

### Confirmation

`tests/roadmap/project_review/test_review_page.py`, `tests/roadmap/project_review/test_review_presentation.py`, `tests/roadmap/project_review/test_review_page_browser.py`, and `tests/invariants/test_adr_records.py` verify the bundled Hummingbird/Vue/OpenUI assets, strict relative URLs, zero `eval` CSP safety, light/dark switching, and rendered Chart.js canvases.

## Leaving the Tool

Interface: Static HTML pages embed JSON payloads in `<script type="application/json">` blocks and load relative `assets/ui/devops-ui.css` and `assets/ui/devops-ui.iife.js` through the single Python asset registry in `src/devops_cli/roadmap/project_review/assets.py`.

Revisit when: `@hummingbirdui/hummingbird` or `@openuidev/vue-lang` becomes unmaintained for 365 days, drops MIT licensing, introduces a CSP-incompatible runtime dependency, or grows the IIFE bundle past 500 KiB.

Exit cost: Replacing the frontend stack touches `web/`, `package.json`, `src/devops_cli/roadmap/project_review/assets.py`, `review.html.j2`, and `src/devops_cli/store/indexes.py` (~1 day and <40k tokens) without changing `data.json` schemas or content-store URLs.

## More Information

- Issue `#10090`
- Spec: [roadmap-project-review-page](../../openspec/specs/roadmap-project-review-page/spec.md)
- Design standard: [docs/DESIGN.md](../DESIGN.md)

## Status History

2026-12-14: Proposed in #10090.

2026-12-22: Fact out of date: the reports and the content-store indexes read the DTCG token variables through the theme map of `web/src/styles.css`, not the default theme of Hummingbird (#10919).
