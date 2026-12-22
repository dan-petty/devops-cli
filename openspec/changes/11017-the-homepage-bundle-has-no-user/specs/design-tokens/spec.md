## MODIFIED Requirements

### Requirement: Contrast and token-only maps for hosted service UIs
Every hand-written hosted UI map in `src/devops_cli/design/css/hosted/` MUST read only CSS custom properties (`var(--...)`) with zero color literals (`css-color-literal`). Every mapped text, muted-text, link, and status foreground/background pair declared by those maps SHALL achieve WCAG 2.2 AA contrast (>= 4.5:1) and border/focus pairs >= 3.0:1 in both `light` and `dark` themes.

#### Scenario: Hosted UI color pairs pass contrast in both themes
- **WHEN** `tests/design/test_contrast.py` checks every mapped foreground/background pair parsed from `src/devops_cli/design/css/hosted/argocd.css` and `gitea.css`
- **THEN** every pair passes WCAG 2.2 AA in both `light` and `dark` themes with zero failures

#### Scenario: Hosted UI CSS maps contain no color literals
- **WHEN** `ast-grep` runs `.ast-grep/rules/css-color-literal.yml` over `src/devops_cli/design/css/hosted/`
- **THEN** it reports zero findings

## REMOVED Requirements

### Requirement: Hosted service UI token stylesheets
**Reason**: Homelab runs a Vue start page and loads no Homepage bundle (#11017). The hosted UI bundles are `argocd` and `gitea` only.
**Migration**: The requirement "Hosted service UI bundles for Argo CD and Gitea" holds the bundle rules, the themes and the build outputs of `argocd` and `gitea`.

## ADDED Requirements

### Requirement: Hosted service UI bundles for Argo CD and Gitea
`make design-tokens` SHALL build light (`:root`), dark (`:root`), and auto (`@media`) bundles for `argocd`, and one override bundle for `gitea` scoped to `gitea-light`, `gitea-dark`, and `gitea-auto`, under `src/devops_cli/design/hosted/`. `devops_cli.design.hosted_css(service, mode="auto")` SHALL return the bundle (`"light"`, `"dark"`, `"auto"` for `argocd`; `"auto"` only for `gitea`, raising `ValidationError` otherwise).

#### Scenario: Bundled stylesheets include token layers and service maps
- **WHEN** a caller calls `hosted_css("argocd", "auto")` and `hosted_css("gitea", "auto")`
- **THEN** `argocd` contains base/light `:root` tokens, `@media (prefers-color-scheme: dark)` overrides, and its map; and `gitea` contains base tokens, light/dark/auto `html[data-theme=...]` token rules, and its scoped map with no `@import` or `--is-dark-theme`

#### Scenario: Standalone light and dark stylesheets are built
- **WHEN** `make design-tokens` runs
- **THEN** `src/devops_cli/design/hosted/` contains `-light.css`, `-dark.css`, and `.css` for `argocd`, and only `gitea.css` for `gitea` (no `gitea-light.css` or `gitea-dark.css`)

#### Scenario: Gitea rejects non-auto theme modes
- **WHEN** a caller invokes `hosted_css("gitea", "light")` or `hosted_css("gitea", "dark")`
- **THEN** `hosted_css` raises `ValidationError`

### Requirement: Hosted UI inventory omits a service with no bundle
The design package SHALL list only `argocd` and `gitea` as hosted UIs. `hosted_css` SHALL raise `ValidationError` for every other service name, including `homepage`.

#### Scenario: The hosted UI inventory lists two services
- **WHEN** a caller reads `devops_cli.design.HOSTED_UIS` and calls `hosted_css("homepage")`
- **THEN** `HOSTED_UIS` is `("argocd", "gitea")`, `_HOSTED_SERVICE_MODES` has no `"homepage"` key, and `hosted_css("homepage")` raises `ValidationError`

### Requirement: The repository and token build hold no Homepage bundle
The repository and `make design-tokens` SHALL hold no Homepage stylesheet, token layer, token-only map or Style Dictionary config.

#### Scenario: Homepage files are absent
- **WHEN** a test looks for the removed Homepage files
- **THEN** `src/devops_cli/design/hosted/homepage.css`, `src/devops_cli/design/hosted/tokens-homepage-light.css`, `src/devops_cli/design/hosted/tokens-homepage-dark.css`, `src/devops_cli/design/css/hosted/homepage.css`, `design/sd/hosted/homepage-light.json` and `design/sd/hosted/homepage-dark.json` do not exist

#### Scenario: Run the token build
- **WHEN** `make design-tokens` runs after the change
- **THEN** the command exits 0, it writes no file with `homepage` in its name under `src/devops_cli/design/`, and `git diff --exit-code -- docs/assets/css src/devops_cli/design` shows no changed or new file

### Requirement: The design spec names the Vue start page and no orphan stylesheet
`docs/DESIGN.md` SHALL name the Vue start page of `dan-petty/homelab#1491`, SHALL state that dan-petty/homelab does not use Homepage, and SHALL name no `homepage.css`.

#### Scenario: Design spec checks pass
- **WHEN** `tests/design/test_design_spec.py` reads `docs/DESIGN.md`
- **THEN** the `Start page` row names the Vue start page of `dan-petty/homelab#1491` and states that Homelab does not use Homepage, the `Hosted service UIs` row and the inherited-rule bullet name no `homepage.css`, and the test asserts that `docs/DESIGN.md` names no `homepage.css`
