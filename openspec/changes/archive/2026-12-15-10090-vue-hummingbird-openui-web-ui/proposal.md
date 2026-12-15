# Proposal: #10090

## Why

Hand-maintained Jinja2 HTML fragments, bespoke report CSS tokens, and custom vanilla DOM scripts are costly to maintain across project review pages and content-store directory indexes. The owner decided to standardize all web UI work on Vue 3, Hummingbird (`@hummingbirdui/hummingbird` default Tailwind CSS v4 theme), and OpenUI (`@openuidev/vue-lang`), retiring custom DTCG report CSS tokens on HTML reports and bucket index pages.

## What Changes

- Add ADR 0075 (`docs/adr/0075-vue-hummingbird-and-openui-build-web-uis.md`, `kind: tool`, amending ADR 0024) and update `docs/DESIGN.md` to record Vue 3, `@hummingbirdui/hummingbird`, `@openuidev/vue-lang`, `zod`, `tailwindcss` v4, and Vite IIFE bundling as the standard web UI stack.
- Add a `web/` frontend workspace (`web/vite.config.ts`, `web/src/`) built via `make web-ui` into packaged shared assets (`src/devops_cli/roadmap/project_review/assets/ui/devops-ui.css` and `devops-ui.iife.js`), keeping `chart.umd.min.js` external so every packaged file stays under 500 KiB and CSP-clean (`script-src 'self'`, zero `eval` / `new Function`, `file://`-compatible).
- Define the OpenUI Vue component library (`createLibrary`, `defineComponent`, Zod v4 schemas, `<Renderer>`) and Hummingbird UI components for Project Reviews (KPI cards, SRE SLOs, CI/CD baseline, tabbed & searchable Work Breakdown, Chart.js cards, Narrative/OpenUI Lang blocks, collapsible coverage disclosures) and Store Index pages (bucket root, kind directory, repository window list).
- Migrate `src/devops_cli/roadmap/project_review/assets.py`, `templates/review.html.j2`, `page.py`, `publish.py`, and `src/devops_cli/store/indexes.py` to load the shared Hummingbird + Vue + OpenUI bundle with accessible semantic HTML fallback.

## Capabilities

### Modified Capabilities
- `roadmap-project-review-page`: Render project reviews and content-store index pages with the shared Vue 3, Hummingbird (Tailwind CSS v4 default theme), OpenUI (`@openuidev/vue-lang`), and Chart.js bundle hosted under relative `assets/` paths.

## Impact

- `docs/adr/0075-vue-hummingbird-and-openui-build-web-uis.md`, `docs/adr/0024-*.md`, `docs/adr/README.md`, `docs/DESIGN.md`
- `package.json`, `package-lock.json`, `Makefile`, `.gitattributes`
- `web/` (Vite + Vue 3 + Hummingbird + OpenUI source)
- `src/devops_cli/roadmap/project_review/{assets.py,assets/ui/*,page.py,publish.py,templates/review.html.j2}`
- `src/devops_cli/store/indexes.py`
- `src/devops_cli/config/constants.py`
- `tests/roadmap/project_review/{test_review_page.py,test_review_presentation.py}`

## Feasibility

Verified with a live build probe using `npm install --ignore-scripts` on Node v24.24.0:
- `vue@3.5.47`, `@hummingbirdui/hummingbird@1.4.1`, `@openuidev/vue-lang@1.3.0`, `zod@4.6.7`, `tailwindcss@4.3.5`, `@tailwindcss/vite@4.3.5`, `vite@8.4.3`, `@vitejs/plugin-vue@6.1.1` — all MIT-licensed, 0 npm audit vulnerabilities.
- Vite IIFE bundle + CSS built in <1 s, emits zero `eval(` or `new Function`, and keeps each asset under 500 KiB when `chart.umd.min.js` remains external.

## Existing Tool Considered

Adopts Vue 3, Hummingbird (`@hummingbirdui/hummingbird`), OpenUI (`@openuidev/vue-lang`), Tailwind CSS v4, Chart.js, and Vite directly rather than building custom component libraries, CSS token systems, or generative-UI parsers.
