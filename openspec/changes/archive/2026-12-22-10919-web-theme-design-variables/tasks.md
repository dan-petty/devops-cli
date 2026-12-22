# Tasks

## 1. The theme map of the web stylesheet (behavior)

Kind: behavior. Reads: `web/src/styles.css`, `src/devops_cli/design/tokens-base.css`, `src/devops_cli/design/tokens-light.css`, `.ast-grep/rules/css-color-literal.yml`, `docs/DESIGN.md`.
Changes: `tests/design/test_web_theme.py`, `.ast-grep/rules/css-color-literal.yml`, `.ast-grep/rules/css-font-literal.yml`, `.ast-grep/rule-tests/css-font-literal-test.yml`, `.pre-commit-config.yaml`, `web/src/styles.css`, `src/devops_cli/roadmap/project_review/assets/ui/devops-ui.css`.

- [x] 1.1 Add the failing tests of the variables that the stylesheet reads, of the theme map and of the bundle. Add `web/src/` to the rule `css-color-literal` and to the hook `ast-grep-scan`, and add the rule `css-font-literal` with its cases.
  - Verification: `$ uv run pytest tests/design/test_web_theme.py`
- [x] 1.2 Import the token CSS files, write the theme map, change each rule to token variables and delete the `--exec-*` variables.
  - Verification: `$ uv run ast-grep scan web/src src/devops_cli/design/css docs/assets/css/site`
- [x] 1.3 Build the bundle with `make web-ui` and keep `devops-ui.iife.js` of git.
  - Verification: `$ uv run pytest tests/design/test_web_theme.py tests/docs/test_vue_pages.py`

## 2. The report components of the report stylesheet (behavior)

Kind: behavior. Reads: `src/devops_cli/design/css/report.css`, `src/devops_cli/templates/report.html.j2`, `web/src/styles.css`.
Changes: `src/devops_cli/design/css/report.css`, `tests/design/test_web_theme.py`.

- [x] 2.1 Add the failing test that compares the variables of the 9 report components in `report.css`, in `web/src/styles.css` and in the bundle.
  - Verification: `$ uv run pytest tests/design/test_web_theme.py`
- [x] 2.2 Give the components of `report.css` the variables and the look of the web stylesheet.
  - Verification: `$ uv run pytest tests/design`

## 3. The contrast of a report and of an index (behavior)

Kind: behavior. Reads: `.github/scripts/docs_theme_check.py`, `tests/support/chrome.py`, `src/devops_cli/store/indexes.py`, `src/devops_cli/roadmap/project_review/page.py`.
Changes: `.github/scripts/docs_theme_check.py`, `tests/design/test_web_theme.py`, `Makefile`, `src/devops_cli/roadmap/runner_tools.py`.

- [x] 3.1 Give the contrast check of the docs script as `contrast_pairs` and `contrast_failures`.
  - Verification: `$ uv run pytest tests/docs/test_docs_theme_check.py`
- [x] 3.2 Add the test in Google Chrome of a generated project review and of a generated content-store index at 400 px and 1280 px in both schemes, and add the module to `make test-browser` and to the reason text of `google-chrome`.
  - Verification: `$ make test-browser`
- [x] 3.3 Look at the 8 views in both themes and record the lowest contrast ratio.
  - Verification: `$ make test-browser`

## 4. The documents (mechanical)

Kind: mechanical. Changes: `docs/DESIGN.md`, `docs/adr/0075-vue-hummingbird-and-openui-build-web-uis.md`.

- [x] 4.1 Name the map in the rows "Reports", "Content-store indexes" and "HTML artifacts of agents", name the two ast-grep rules, and add the line of the status history of ADR 0075.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- The build of `devops-ui.iife.js` and the rules of the old shell classes of `web/src/styles.css`: #10939.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
