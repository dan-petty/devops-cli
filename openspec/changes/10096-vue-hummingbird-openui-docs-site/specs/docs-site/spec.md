## ADDED Requirements

### Requirement: Vue, Hummingbird, and OpenUI GitHub Pages site builder
`devops docs site build --renderer vue` SHALL build a self-hosted static GitHub Pages site styled with the shared Vue 3, Hummingbird, and OpenUI bundle (`assets/ui/devops-ui.css`, `assets/ui/devops-ui.iife.js`), client-side `search-index.json`, `.nojekyll`, and `devops-build-commit` meta tags for any repository with or without `zensical.toml` or `.nav.yml`.

#### Scenario: Minimal repository builds a complete Vue and Hummingbird Pages site
- **WHEN** `build_vue_docs_site()` runs on a repository containing `README.md` and `docs/guide.md` with no `zensical.toml` and no `.nav.yml`.
- **THEN** The output directory holds `index.html`, `docs/guide/index.html`, `search-index.json`, `.nojekyll`, and `assets/ui/devops-ui.{css,iife.js}`, holds zero `.md` files and zero external asset URLs, rewrites relative `.md` links and non-published repo file links, and passes `--strict` validation.
