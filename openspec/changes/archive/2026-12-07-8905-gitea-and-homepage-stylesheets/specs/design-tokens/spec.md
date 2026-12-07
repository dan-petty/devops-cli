## MODIFIED Requirements

### Requirement: Hosted service UI token stylesheets
`make design-tokens` SHALL build light (`:root`), dark (`:root`), and auto (`@media`) bundles for `argocd`, one override bundle for `gitea` scoped to `gitea-light`, `gitea-dark`, and `gitea-auto`, and one `:root`/`html.dark` bundle for `homepage`, under `src/devops_cli/design/hosted/`. `devops_cli.design.hosted_css(service, mode="auto")` SHALL return the bundle (`"light"`, `"dark"`, `"auto"` for `argocd`; `"auto"` only for `gitea` and `homepage`, raising `ValidationError` otherwise).

#### Scenario: Bundled stylesheets include token layers and service maps
- **WHEN** a caller calls `hosted_css("argocd", "auto")`, `hosted_css("gitea", "auto")`, and `hosted_css("homepage", "auto")`
- **THEN** `argocd` contains base/light `:root` tokens, `@media (prefers-color-scheme: dark)` overrides, and its map; `gitea` contains base tokens, light/dark/auto `html[data-theme=...]` token rules, and its scoped map with no `@import` or `--is-dark-theme`; and `homepage` contains base/light `:root` tokens, `html.dark` tokens, and its map

#### Scenario: Standalone light and dark stylesheets are built
- **WHEN** `make design-tokens` runs
- **THEN** `src/devops_cli/design/hosted/` contains `-light.css`, `-dark.css`, and `.css` for `argocd`, only `gitea.css` for `gitea` (no `gitea-light.css` or `gitea-dark.css`), and only `homepage.css` for `homepage`

#### Scenario: Homepage rejects non-auto theme modes
- **WHEN** a caller invokes `hosted_css("homepage", "light")` or `hosted_css("homepage", "dark")`
- **THEN** `hosted_css` raises `ValidationError`

#### Scenario: Gitea rejects non-auto theme modes
- **WHEN** a caller invokes `hosted_css("gitea", "light")` or `hosted_css("gitea", "dark")`
- **THEN** `hosted_css` raises `ValidationError`
