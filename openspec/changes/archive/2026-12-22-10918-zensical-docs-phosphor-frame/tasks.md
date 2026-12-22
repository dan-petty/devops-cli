# Tasks

## 1. The stylesheet of the design package in the stage (behavior)

Kind: behavior. Reads: `src/devops_cli/design/export.py`, `zensical.toml`.
Changes: `src/devops_cli/docs/site.py`, `zensical.toml`, `tests/docs/test_site.py`, `tests/docs/test_site_theme.py`.

- [x] 1.1 Add the failing tests: the stage writes `phosphor.css` for a site that names it, and `extra_css` loads it between the token files and `theme.css`.
  - Verification: `$ uv run pytest tests/docs/test_site.py tests/docs/test_site_theme.py`
- [x] 1.2 Write the stylesheet in `stage_site`, and add the path to `extra_css`.
  - Verification: `$ uv run pytest tests/docs/test_site.py tests/docs/test_site_theme.py`

## 2. The frame (behavior)

Kind: behavior. Reads: `src/devops_cli/design/css/phosphor.css`, `src/devops_cli/design/css/docs-site.css`, the templates and the stylesheet of the installed `zensical_ui` package, `docs/DESIGN.md` ("Type", "Spacing and layout", "Table rules", "Phosphor layer").
Changes: `docs/assets/css/site/theme.css`, `overrides/main.html`, `overrides/404.html`, `overrides/partials/logo.html`, `overrides/partials/copyright.html`, `zensical.toml`, `tests/docs/test_site_theme.py`, `tests/design/test_design_spec.py`.

- [x] 2.1 Add the failing tests: no color literal and only the two breakpoints in `theme.css`, one line for each token with a length in rem, the root font size, the classes of each override template, and the contrast of the text of a code block on a screen panel.
  - Verification: `$ uv run pytest tests/docs/test_site_theme.py`
- [x] 2.2 Write the override templates, set `pymdownx.highlight.css_class`, and write the frame rules of `theme.css`.
  - Verification: `$ uv run pytest tests/docs/test_site_theme.py`
- [x] 2.3 Add the tests of the open page of the navigation, of the search button on hover and with focus, of the brand on one line and of the visual order, and write their rules.
  - Verification: `$ uv run pytest tests/docs/test_site_theme.py tests/design/test_design_spec.py`
- [x] 2.4 Build the site and look at the home page, the documentation overview, a guide with a table and a code block, a command page and the 404 page next to the concept and to a site of the Vue renderer, in both themes at 1280 px and 400 px. Measure the sideways scroll at 320 px, 768 px and 1920 px.
  - Verification: `$ uv run devops docs site build --strict`

## 3. The layout check (behavior)

Kind: behavior. Reads: `.github/workflows/docs-site.yml`.
Changes: `.github/scripts/docs_theme_check.py`, `tests/docs/test_docs_theme_check.py`, `.github/workflows/docs-site.yml`.

- [x] 3.1 Add the failing tests: the failures of the frame, the open page of the navigation and the frame of the 404 page.
  - Verification: `$ uv run pytest tests/docs/test_docs_theme_check.py`
- [x] 3.2 Add the frame check to each view, add the documentation overview to the pages, and read the HTML of the 404 page.
  - Verification: `$ uv run python .github/scripts/docs_theme_check.py .data/site-src/site`
- [x] 3.3 Add `phosphor.css` of the design package to the path filter of `docs-site.yml`.
  - Verification: `$ uv run pre-commit run --files .github/workflows/docs-site.yml`

## 4. The documents (mechanical)

Kind: mechanical. Changes: `docs/DESIGN.md`, `docs/SDLC.md`, `openspec/specs/docs-site/spec.md`.

- [x] 4.1 Write the new frame into the row "Docs site" of "Rules for each target", and the stage, the path filter and the layout check into `docs/SDLC.md`.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- The header and the tabs get the class `phosphor-menu` and a hot key only with a copy of two templates of the theme. The design gives the reason against the copies. An owner decision for the copies is a new item.
- The published site of devops-cli is a site of the Vue renderer, so no Pages run shows this frame. A second agent in a separate session compares a local build (`uv run devops docs site build --serve`) with the acceptance criteria of #10918 in one comment.
- Index cards need one Markdown source that the two renderers show: a new item.
- `docs/SDLC.md` says that the Pages workflow runs the Zensical build. The shared workflow runs the Vue renderer: a new item.
- Pending a person: the merge of the pull request, because only a person merges a pull request outside homelab.
