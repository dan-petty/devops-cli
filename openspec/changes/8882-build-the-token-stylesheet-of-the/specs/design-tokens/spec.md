## MODIFIED Requirements

### Requirement: Hosted service UI token stylesheets
`make design-tokens` SHALL build light (`:root`), dark (`:root`), and auto (`@media`) bundles for `argocd` and `gitea`, and a combined `:root`/`html.dark` bundle for `homepage`, under `src/devops_cli/design/hosted/` using `design/sd/hosted/` and `src/devops_cli/design/css/hosted/`. `devops_cli.design.hosted_css(service, mode="auto")` SHALL return the bundle (`"light"`, `"dark"`, `"auto"` for `argocd`/`gitea`; `"auto"` only for `homepage`, raising `ValidationError` otherwise).

#### Scenario: Bundled stylesheets include token layers and service maps
- **WHEN** a caller calls `hosted_css("argocd", "auto")`, `hosted_css("gitea", "auto")`, and `hosted_css("homepage", "auto")`
- **THEN** `argocd` and `gitea` stylesheets contain the base and light `:root` token variables, the `@media (prefers-color-scheme: dark)` dark token overrides, and the service variable map, and `homepage` contains the base and light `:root` token variables, the `html.dark` dark token variables, and the Homepage variable map

#### Scenario: Standalone light and dark stylesheets are built
- **WHEN** `make design-tokens` runs
- **THEN** `src/devops_cli/design/hosted/` contains matching `-light.css`, `-dark.css`, and `.css` stylesheets for `argocd` and `gitea`, with `--is-dark-theme: true` set for dark Gitea themes, and `homepage.css` for `homepage`

#### Scenario: Homepage rejects non-auto theme modes
- **WHEN** a caller invokes `hosted_css("homepage", "light")` or `hosted_css("homepage", "dark")`
- **THEN** `hosted_css` raises `ValidationError`

### Requirement: Contrast and token-only maps for hosted service UIs
Every hand-written hosted UI map in `src/devops_cli/design/css/hosted/` MUST read only CSS custom properties (`var(--...)`) with zero color literals (`css-color-literal`). Every mapped text, muted-text, link, and status foreground/background pair declared by those maps SHALL achieve WCAG 2.2 AA contrast (>= 4.5:1) and border/focus pairs >= 3.0:1 in both `light` and `dark` themes.

#### Scenario: Hosted UI color pairs pass contrast in both themes
- **WHEN** `tests/design/test_contrast.py` checks every mapped foreground/background pair parsed from `src/devops_cli/design/css/hosted/argocd.css`, `gitea.css`, and `homepage.css`
- **THEN** every pair passes WCAG 2.2 AA in both `light` and `dark` themes with zero failures

#### Scenario: Hosted UI CSS maps contain no color literals
- **WHEN** `ast-grep` runs `.ast-grep/rules/css-color-literal.yml` over `src/devops_cli/design/css/hosted/`
- **THEN** it reports zero findings
