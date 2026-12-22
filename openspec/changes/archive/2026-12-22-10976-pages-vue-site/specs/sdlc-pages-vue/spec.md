# sdlc-pages-vue Specification

## Purpose

Keep `docs/SDLC.md` aligned with the Vue GitHub Pages deployment workflow.

## ADDED Requirements

### Requirement: SDLC page names the Vue Pages build
The `pages.yml` paragraph in `docs/SDLC.md` SHALL name the Vue renderer and the shared workflow, SHALL state that the Zensical build is a pull request check only, and SHALL NOT state that Pages deploys `.data/site-src/site/`.

#### Scenario: SDLC page describes the Vue Pages build
- **WHEN** `tests/docs/test_sdlc_pages.py` runs
- **THEN** the paragraph names `vue` and `dan-petty/github-workflows/.github/workflows/pages.yml`, states that the Zensical build is a pull request check only, and omits `.data/site-src/site/`.
