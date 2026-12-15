# Design

## Decisions

1. **IIFE bundle + external `chart.umd.min.js`**: Vite compiles `web/src/main.ts` as an IIFE (`devops-ui.iife.js`) plus extracted stylesheet (`devops-ui.css`), with `chart.js` marked external and mapped to global `Chart`. Classic `<script defer>` avoids CORS failures on offline `file://` URLs (required by offline `rebuild` and Playwright tests), obeys strict `Content-Security-Policy: script-src 'self'` with zero `eval`/`new Function`, and keeps every committed asset under 500 KiB.
2. **Hummingbird default Tailwind CSS v4 theme with dual dark-mode variant**: `web/src/styles.css` imports `tailwindcss` and `@hummingbirdui/hummingbird` directly without custom DTCG report tokens, adding a `@custom-variant dark` rule that responds to both `[data-theme="dark"]` and `@media (prefers-color-scheme: dark)` (unless `[data-theme="light"]` is explicitly set).
3. **OpenUI Vue component library (`@openuidev/vue-lang` + `zod/v4`)**: All web UI building blocks are registered in `web/src/openui/library.ts` via `defineComponent` + `createLibrary`, using `componentRenderProps()` for Vue 3 SFC props. The `<Renderer>` renders OpenUI Lang strings when present and exposes `window.DevOpsWebUI.library` for generative UI surfaces.
4. **Progressive enhancement with full semantic HTML fallback**: Jinja2 (`review.html.j2`) and store index builders (`store/indexes.py`, `publish.py`) emit accessible semantic HTML inside `#devops-ui-root` alongside embedded `<script type="application/json">` data payloads (`review-page-data`, `review-charts-data`, `store-index-data`). Zero-JS readers and static tests still see every title, breadcrumb, summary, `<figcaption>`, `<details>` table, and link; browsers hydrate into interactive Hummingbird + Vue + Chart.js views.

## Rejected alternatives

- **ES module `<script type="module">` bundle**: Blocked by Chromium CORS policy when opening offline rebuilt HTML files over `file://`.
- **Running Node/Vite inside `devops roadmap review rebuild`**: Violates zero-dependency offline Python rebuilds and bloats the container image.
- **Bundling `chart.js` inside `devops-ui.iife.js`**: Pushes the single JS artifact over the 500 KiB pre-commit large-file threshold and reduces browser cache reuse.
