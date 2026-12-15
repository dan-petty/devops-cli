# Design: Vue 3, Hummingbird, and OpenUI GitHub Pages Builder

- `src/devops_cli/docs/vue_pages.py` discovers root Markdown documents and `docs/**/*.md` (excluding `docs/agent/`), infers `site_name`, `repo_url`, and `version` from `zensical.toml`/`pyproject.toml`/`package.json`/`version.txt`/git origin, parses `.nav.yml` when present or builds grouped navigation automatically, rewrites external repo links via `_GitHubLinks` and internal `.md` links to clean relative directory URLs, renders HTML with `markdown-it-py`, and emits static HTML + `search-index.json` + `.nojekyll` + shared `assets/ui/devops-ui.{css,iife.js}`.
- `web/src/components/DocsSiteSearch.vue` and `data-ui-mode="docs"` hydrate search, System/Light/Dark theme switching, and the OpenUI build-metadata banner while keeping full semantic SSR HTML readable without JS.

## Rejected Alternatives

- Adding VitePress or Starlight as a separate Node toolchain: rejected because ADR 0075 standardizes on Vue 3 + Hummingbird + OpenUI, and a pure-Python `markdown-it-py` generator reusing `devops-ui.{css,iife.js}` runs inside `devops-cli` with zero Node runtime required on caller CI runners.
