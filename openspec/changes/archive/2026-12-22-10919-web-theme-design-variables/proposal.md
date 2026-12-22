# Proposal: #10919

## Why
The reports, the content-store indexes and the docs search of #10919 use the default theme of Hummingbird (ADR 0075). `web/src/styles.css` holds 19 lines with a color literal, and no page of the bundle reads a design variable. `src/devops_cli/design/css/report.css` reads the design variables, but its report components have another look. Thus a report does not look like the other pages of the project.

## What Changes
- `web/src/styles.css` imports the four token CSS files and maps the theme variables of Tailwind CSS v4 and of Hummingbird to the token variables: 47 color variables, 3 font keys, 9 font weights and 8 radius keys. Each rule of the file reads token variables for its colors, its fonts, its weights and its radii.
- The bundle `assets/ui/devops-ui.css` is the build of that file (`make web-ui`).
- `report.css` gets the look of the web UI for the components `.section-nav`, `.label-pill`, `.empty-state`, `.chart-card`, `.coverage-details` and `.status-mark`. The 9 report components read the same color, font and radius variables in the two files.
- The ast-grep rule `css-color-literal` also scans `web/src/`, and the new rule `css-font-literal` refuses a font name in hand-written CSS.
- `.github/scripts/docs_theme_check.py` gives its contrast check as two functions. A test of the job Browser runs them on a generated project review and on a generated content-store index.
- The rows "Reports", "Content-store indexes" and "HTML artifacts of agents" of `docs/DESIGN.md` name the map.
- The change deletes the variables `--exec-ok`, `--exec-warn`, `--exec-fail`, `--exec-info`, `--exec-hairline` and `--exec-wash` of `web/src/styles.css` and their three rule blocks.

The look of a report and of an index changes, so the change has a spec delta. The change fits one pull request.

## Capabilities
- `web-ui-theme` (new): the theme map of the web UI bundle, its one token source, the contrast of a report and of an index, and the rows of the design spec.
- `shared-report-layout` (modified): the requirement "Token-only stylesheet" also holds the font rule and the report components.

## Impact
Each page that loads the bundle gets the colors, the fonts and the radii of the design tokens in both themes: the project reviews, the content-store indexes, and the search field and the theme switch of the sites of the Vue renderer. The stack does not change (Vue, Hummingbird, Tailwind CSS v4, OpenUI, Chart.js). The script of the bundle does not change. The colors of the Chart.js charts stay in `web/src/theme.ts`.

## Feasibility
- The bundle has no design variable: `grep -c -- '--color-bg' src/devops_cli/roadmap/project_review/assets/ui/devops-ui.css` gives 0 at `origin/main` (b233fd2ae), and `review.html.j2:22` and `store/indexes.py` load only that stylesheet.
- The 19 lines: `ast-grep scan` with the rule `css-color-literal` on `web/src/styles.css` gives 19 findings at `origin/main`. On `report.css` it gives 0: the report stylesheet is already free of literals, and the hook `ast-grep-scan` holds it so.
- A map in `@theme` alone fails in the dark theme. A scratch build with `--background-color-default: var(--color-bg)` in `@theme` (Tailwind CSS 4.3.5, Hummingbird 1.4.1) gave 1 declaration `var(--color-bg)` and 2 declarations `var(--color-gray-950)`: `themes/default.css` of Hummingbird sets each color again under `@variant dark`. A rule of the theme layer after the import gives the last value: the test of the bundle and the browser test prove it.
- `@theme inline reference` for `--radius-sm` and `--font-weight-semibold` makes Tailwind CSS write no value for a name that a token has: the build holds 1 declaration `--radius-sm:2px`.
- The build: `make web-ui` (Vite 8.4.5). A build of the unchanged source changes `devops-ui.iife.js` (20 insertions, 9 deletions, Vue 3.5.47 to 3.5.48, #10939) and does not change `devops-ui.css`.
- The contrast check of the docs site is `check_view` of `.github/scripts/docs_theme_check.py`: the axe rule `color-contrast` through axe-playwright-python 0.1.10, with 4.5:1 for each text pair. The job Browser installs each dependency group (`setup-toolchain`: `uv sync --locked --all-groups --all-extras`), so it has the package.
- A Chromium 159 of the local Playwright image drew the 8 views: 0 failures, lowest ratio 4.84:1 (`.status-warn`, light theme), no sideways scroll.

## Existing Tool Considered
- Tailwind CSS v4 theme variables (`@theme`, in use, ADR 0075) and the theme layer of Hummingbird hold the map. The change builds no theme tool.
- ast-grep (in use, `.ast-grep/rules/css-color-literal.yml`) finds a color literal and a font name. The change adds one rule file and no scan code.
- axe-core through axe-playwright-python (in use by the docs check) computes each text pair. The change holds no contrast code.
- coloraide (in use) changes a computed color to hex in the browser test.
