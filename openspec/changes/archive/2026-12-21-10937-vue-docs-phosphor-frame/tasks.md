# Tasks

## 1. The markup of the frame (behavior)

Kind: behavior. Reads: `src/devops_cli/docs/vue_pages.py`, `src/devops_cli/design/css/phosphor.css`, `web/src/components/DocsSiteSearch.vue`, `web/src/components/ThemeSwitcher.vue`.
Changes: `src/devops_cli/docs/vue_pages.py`, `src/devops_cli/design/export.py`, `src/devops_cli/design/__init__.py`, `tests/docs/test_vue_pages.py`.

- [x] 1.1 Add the failing tests: the frame and the design stylesheet, the screen panel and the scroll box, the order of the navigation, the title of a page, and the site with one page.
  - Verification: `$ uv run pytest tests/docs/test_vue_pages.py`
- [x] 1.2 Add the failing tests: the role and the name of each scroll box, the site with one page and a Project review link, the escape of the brand and of the kicker, and the id of the main part.
  - Verification: `$ uv run pytest tests/docs/test_vue_pages.py`
- [x] 1.3 Add `docs_site_css()` and write the frame in `_render_page_html`.
  - Verification: `$ uv run pytest tests/docs/test_vue_pages.py`

## 2. The stylesheet of the frame (behavior)

Kind: behavior. Reads: `docs/DESIGN.md` ("Type", "Table rules", "Phosphor layer"), `src/devops_cli/design/tokens-base.css`.
Changes: `src/devops_cli/design/css/docs-site.css`, `tests/docs/test_vue_site_layout.py`, `Makefile`, `src/devops_cli/roadmap/runner_tools.py`.

- [x] 2.1 Write `css/docs-site.css` with token variables only, and add the tests of its variables, its media rules and its classes.
  - Verification: `$ uv run pytest tests/docs/test_vue_site_layout.py`
- [x] 2.2 Add the layout tests in Google Chrome at 400 px and 1280 px in both color schemes, and add the module to `make test-browser` and to the reason text of `google-chrome`.
  - Verification: `$ make test-browser`
- [x] 2.3 Add the tests in Google Chrome of a jump to a heading at 640 px and 1280 px, of the height of the menu bar before and after the script mounts the search field, and of a table wider than the window at 400 px. Add the test of the spacing of a section and of a table.
  - Verification: `$ make test-browser`
- [x] 2.4 Build the site of dan-petty/resume, a copy of it with one page and a sample with a table and a code block. Look at each one next to the concept in both themes at 1280 px and 400 px.
  - Verification: `$ uv run devops docs site build --renderer vue --root <repository> --output <directory>`

## 3. The documents (mechanical)

Kind: mechanical. Changes: `docs/DESIGN.md`, `openspec/specs/docs-site/spec.md`.

- [x] 3.1 Add the row "Sites of the Vue renderer" to "Rules for each target".
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- The rules of the old shell classes in `web/src/styles.css` and the build of the bundle: #10939.
- The Zensical site of devops-cli: #10918.
- A second agent in a separate session compares `https://dan-petty.github.io/resume/` with the acceptance criteria of #10937 in one comment, after the next Pages run of dan-petty/resume.
- Pending a person: the merge of the pull request, because only a person merges a pull request outside homelab.
