# Proposal: Build GitHub Pages sites with Vue, Hummingbird, and OpenUI

## Why

Issue #10096 adds a reusable Vue 3, `@hummingbirdui/hummingbird`, and `@openuidev/vue-lang` static GitHub Pages builder to `devops docs site build` (ADR 0075) so both `dan-petty/devops-cli` and every other repository under `dan-petty/*` can publish consistent documentation and project sites with zero external CDN requests, System/Light/Dark theming, and client-side search.

## What Changes

- Add `src/devops_cli/docs/vue_pages.py` implementing `build_vue_docs_site()`, using already-installed `markdown-it-py`, reusing `_GitHubLinks` and `_LinkFinder` from `site.py`, auto-discovering repository metadata/root docs/`docs/**/*.md` even when no `zensical.toml` or `.nav.yml` exists, and bundling the shared `assets/ui/devops-ui.{css,iife.js}` plus `search-index.json` and `.nojekyll`.
- Add `DocsSiteSearch.vue` and `data-ui-mode="docs"` hydration in `web/src/main.ts` plus `.docs-prose` styles in `web/src/styles.css`, and rebuild `assets/ui/devops-ui.{css,iife.js}`.
- Extend `devops docs site build` with `--renderer <zensical|vue>` and `--output <dir>` (keeping `--renderer zensical` default when `zensical.toml` exists for full backward compatibility, and automatically using the Vue renderer for repositories without `zensical.toml`).
- Add comprehensive unit tests in `tests/docs/test_vue_pages.py`.

This change fits one pull request.

## Feasibility

Confirmed in `pyproject.toml` (`markdown-it-py==4.3.0` and `tree-sitter-markdown==0.5.4` are already core runtime dependencies) and `src/devops_cli/roadmap/project_review/assets/ui/` (the Vue 3 + Hummingbird + OpenUI Vite bundle is already packaged and < 500 KiB).

## Existing Tool Considered

Uses the already-bundled open MIT libraries `markdown-it-py`, `vue`, `@hummingbirdui/hummingbird`, `@openuidev/vue-lang`, and `tailwindcss` rather than introducing a second static site generator binary (cost: ~1 hour, ~35k tokens, zero new dependencies). Existing Zensical build paths remain intact until repositories migrate.
