# design-tokens Specification

## Purpose
The design tokens are the one source of the colors, fonts and sizes of every devops-cli artifact. The package reads the built tokens of each theme, and each color token holds the contrast rule that it passes.

## Requirements

### Requirement: The package reads the tokens of each theme
`devops_cli.design.tokens(mode)` SHALL return the base tokens and the colors of the theme `light` or `dark`, by the CSS variable name without `--`. The light and the dark theme SHALL hold the same names in the token sources, in the flat JSON and in each built CSS file.

#### Scenario: A theme holds the base tokens and its own colors
- **WHEN** a caller reads `tokens("light")` and `tokens("dark")`
- **THEN** each result holds 88 tokens, with `color-bg` `#ffffff` in the light theme and `#151514` in the dark theme

#### Scenario: The themes hold the same names
- **WHEN** the test compares the names of the light and the dark theme in the sources, the flat JSON and each CSS file
- **THEN** each pair holds the same names

### Requirement: Each color token passes its contrast rule
Each contrast rule that a color token declares in `$extensions.devops-cli.contrast` SHALL hold on the built values of each theme. A rule marked `grafana` SHALL also hold on the four Grafana backgrounds.

#### Scenario: Every declared rule passes
- **WHEN** the test computes the WCAG 2.x ratio of each rule in both themes
- **THEN** 37 rules for each theme pass and none fails

#### Scenario: A token under its minimum fails
- **WHEN** a light `color.fg` of `#aaaaaa` is checked
- **THEN** its rules on `color-bg` (2.32:1) and `color-surface` (2.15:1) fail

### Requirement: The categorical colors stay apart for colorblind readers
The categorical colors of each theme SHALL be 12 or more apart (CIEDE2000) under normal vision and simulated protanopia, deuteranopia and tritanopia, and 15 or more from each status color and each color of the Google logo.

#### Scenario: The gates pass in both themes
- **WHEN** the test computes the distances of the three categorical colors of each theme
- **THEN** each gate passes

### Requirement: Grafana status color access
`devops_cli.design` SHALL ship `roles.ini` with matching status role keys across `[styles]`, `[grafana]`, and the design tokens, and SHALL expose `grafana_color(role)` to read `[grafana]`.

#### Scenario: Grafana status colors
- **WHEN** a caller invokes `grafana_color("ok")`, `grafana_color("warn")`, and `grafana_color("error")`
- **THEN** it returns `"text"`, `"semi-dark-orange"`, and `"red"`, and status role keys match `tokens("dark")`

### Requirement: Textual theme registration
`devops_cli.design.textual_theme(mode)` SHALL return a Textual `Theme` (`devops-light` or `devops-dark`) mapping `primary` to `color-accent`, `warning` to `color-status-warn`, `error` to `color-status-error`, `success` to `color-status-ok`, `foreground` to `color-fg`, `background` to `color-bg`, and `surface` and `panel` to `color-surface`.

#### Scenario: Theme mode selection
- **WHEN** a test calls `textual_theme("dark")` and `textual_theme("light")`
- **THEN** each returned `Theme` matches the corresponding token palette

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

### Requirement: Contrast and token-only maps for hosted service UIs
Every hand-written hosted UI map in `src/devops_cli/design/css/hosted/` MUST read only CSS custom properties (`var(--...)`) with zero color literals (`css-color-literal`). Every mapped text, muted-text, link, and status foreground/background pair declared by those maps SHALL achieve WCAG 2.2 AA contrast (>= 4.5:1) and border/focus pairs >= 3.0:1 in both `light` and `dark` themes.

#### Scenario: Hosted UI color pairs pass contrast in both themes
- **WHEN** `tests/design/test_contrast.py` checks every mapped foreground/background pair parsed from `src/devops_cli/design/css/hosted/argocd.css`, `gitea.css`, and `homepage.css`
- **THEN** every pair passes WCAG 2.2 AA in both `light` and `dark` themes with zero failures

#### Scenario: Hosted UI CSS maps contain no color literals
- **WHEN** `ast-grep` runs `.ast-grep/rules/css-color-literal.yml` over `src/devops_cli/design/css/hosted/`
- **THEN** it reports zero findings

### Requirement: Hosted service UI inventory in the design spec
`docs/DESIGN.md` SHALL include a `"Hosted service UIs"` row under `"Rules for each target"` and an inventory table listing all nine hosted service UIs (`Argo CD`, `Gitea`, `Grafana`, `Open WebUI`, `LiteLLM`, `Qdrant`, `Mattermost`, `Prometheus`, `Traefik`), each with its upstream-supported look-and-feel option, an upstream documentation link, and the decision.

#### Scenario: All nine hosted UIs are documented with upstream sources
- **WHEN** `tests/design/test_design_spec.py` inspects the `"Hosted service UIs"` row and inventory table in `docs/DESIGN.md`
- **THEN** all nine service names appear with non-empty options, HTTP(S) upstream documentation links, and decisions

### Requirement: The docs dark token CSS holds the package dark values
The token build SHALL write docs/assets/css/tokens-dark-docs.css from the config design/sd/dark-docs.json under the selector [data-md-color-scheme="slate"], and that file SHALL hold the same token names and values as src/devops_cli/design/tokens-dark.css.

#### Scenario: The docs dark file and the package dark file
- **WHEN** `uv run devops docs site build --strict` builds the site with `docs/assets/css/tokens-dark-docs.css` and `uv run pre-commit run ast-grep-scan --all-files --hook-stage manual` runs
- **THEN** the dark theme renders under `[data-md-color-scheme="slate"]` using the package dark token values with zero color-literal findings
