## MODIFIED Requirements

### Requirement: Contrast and token-only maps for hosted service UIs
Every hand-written hosted UI map in `src/devops_cli/design/css/hosted/` MUST read only CSS custom properties (`var(--...)`) with zero color literals (`css-color-literal`). Every mapped text, muted-text, link, and status foreground/background pair declared by those maps SHALL achieve WCAG 2.2 AA contrast (>= 4.5:1) and border/focus pairs >= 3.0:1 in both `light` and `dark` themes.

#### Scenario: Hosted UI color pairs pass contrast in both themes
- **WHEN** `tests/design/test_contrast.py` checks every mapped foreground/background pair parsed from `src/devops_cli/design/css/hosted/argocd.css` and `gitea.css`
- **THEN** every pair passes WCAG 2.2 AA in both `light` and `dark` themes with zero failures

#### Scenario: Hosted UI CSS maps contain no color literals
- **WHEN** `ast-grep` runs `.ast-grep/rules/css-color-literal.yml` over `src/devops_cli/design/css/hosted/`
- **THEN** it reports zero findings

### Requirement: Hosted service UI bundles hold the phosphor color variables
Each bundle of `src/devops_cli/design/hosted/` that `devops_cli.design.hosted_css` returns SHALL declare the nine color variables of the phosphor layer (`--color-phosphor`, `--color-amber`, `--color-screen`, `--color-band`, `--color-strip`, `--color-hole`, `--color-glow-text`, `--color-glow-art` and `--color-glow-screen`) with the built value of each theme that the bundle serves.

#### Scenario: Hosted bundles hold the phosphor variables
- **WHEN** a test reads `hosted_css("argocd", "auto")`, `hosted_css("argocd", "light")`, `hosted_css("argocd", "dark")` and `hosted_css("gitea")`
- **THEN** each bundle holds each of the nine variables with the value of `devops_cli.design.tokens(theme)` for each theme that it serves

### Requirement: Hosted service UI maps hold the phosphor colors
Each map of `src/devops_cli/design/css/hosted/` SHALL give `color.phosphor` to the selected item of a navigation. The Gitea map SHALL put `color.screen` behind the console and the code view, and SHALL set each console variable of Gitea to a token. No map SHALL read another color of the phosphor layer. Each pair of text and background of these entries MUST have a WCAG 2.x contrast of 4.5:1 or more in both themes.

#### Scenario: Hosted map holds the phosphor entries
- **WHEN** a test reads each map under `src/devops_cli/design/css/hosted/`
- **THEN** of the nine colors of the layer, the Argo CD map reads `color.phosphor` only, and the Gitea map reads `color.phosphor` for the open tab and `color.screen` for `--color-console-bg` and `--color-code-bg` only

#### Scenario: The selected item shows the phosphor color after an upstream rule
- **WHEN** a browser test loads each bundle, then the rule of the upstream stylesheet that colors the selected item, in the light and in the dark theme
- **THEN** the open page of the Argo CD sidebar and the open tab of Gitea have the computed color `color.phosphor` of that theme, and the items of Argo CD have the background of their map

#### Scenario: Each phosphor pair of a hosted map passes contrast
- **WHEN** `tests/design/test_contrast.py` reads the pairs of text and background that the phosphor entries of the two maps set
- **THEN** it finds 11 pairs, and each pair has 4.5:1 or more in the light and in the dark theme

### Requirement: The design spec states the phosphor colors of the hosted maps
The section "Hosted service UIs" of `docs/DESIGN.md` SHALL name the upstream option of Argo CD and Gitea, and SHALL hold a table with one row for each of the nine colors of the phosphor layer and one column for each of the two UIs. A cell SHALL name the part of the UI that shows the color, or `-` when no part shows it.

#### Scenario: Docs section lists the phosphor colors
- **WHEN** a test reads the section "Hosted service UIs" of `docs/DESIGN.md` and each map
- **THEN** the section names `ui.cssurl` and `header.tmpl`, the rows of the table are the nine colors of the layer, and each map reads the colors of its column and no other color of the layer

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
