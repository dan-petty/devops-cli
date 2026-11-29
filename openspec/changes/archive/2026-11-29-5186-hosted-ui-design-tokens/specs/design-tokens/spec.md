# design-tokens Delta Specification

## ADDED Requirements

### Requirement: Hosted service UI token stylesheets
`make design-tokens` SHALL build light (`:root`), explicit dark (`:root`), and system-following (`@media (prefers-color-scheme: dark)` over light `:root`) stylesheets for `argocd` and `gitea` under `src/devops_cli/design/hosted/` using Style Dictionary configs in `design/sd/hosted/` and token-only maps in `src/devops_cli/design/css/hosted/`. `devops_cli.design.hosted_css(service, mode="auto")` SHALL return the bundled CSS for `"argocd"` or `"gitea"` and `"light"`, `"dark"`, or `"auto"`.

#### Scenario: Bundled stylesheets include token layers and service maps
- **WHEN** a caller calls `hosted_css("argocd", "auto")` and `hosted_css("gitea", "auto")`
- **THEN** each returned stylesheet contains the base and light `:root` token variables, the `@media (prefers-color-scheme: dark)` dark token overrides, and the service variable map

#### Scenario: Standalone light and dark stylesheets are built
- **WHEN** `make design-tokens` runs
- **THEN** `src/devops_cli/design/hosted/` contains matching `-light.css`, `-dark.css`, and `.css` stylesheets for `argocd` and `gitea`, with `--is-dark-theme: true` set for dark Gitea themes

### Requirement: Contrast and token-only maps for hosted service UIs
Every hand-written hosted UI map in `src/devops_cli/design/css/hosted/` MUST read only CSS custom properties (`var(--...)`) with zero color literals (`css-color-literal`). Every mapped text, muted-text, link, and status foreground/background pair declared by those maps SHALL achieve WCAG 2.2 AA contrast (>= 4.5:1) and border/focus pairs >= 3.0:1 in both `light` and `dark` themes.

#### Scenario: Hosted UI color pairs pass contrast in both themes
- **WHEN** `tests/design/test_contrast.py` checks every mapped foreground/background pair parsed from `src/devops_cli/design/css/hosted/argocd.css` and `gitea.css`
- **THEN** every pair passes WCAG 2.2 AA in both `light` and `dark` themes with zero failures

#### Scenario: Hosted UI CSS maps contain no color literals
- **WHEN** `ast-grep` runs `.ast-grep/rules/css-color-literal.yml` over `src/devops_cli/design/css/hosted/`
- **THEN** it reports zero findings

### Requirement: Hosted service UI inventory in the design spec
`docs/DESIGN.md` SHALL include a `"Hosted service UIs"` row under `"Rules for each target"` and an inventory table listing all nine hosted service UIs (`Argo CD`, `Gitea`, `Grafana`, `Open WebUI`, `LiteLLM`, `Qdrant`, `Mattermost`, `Prometheus`, `Traefik`), each with its upstream-supported look-and-feel option, an upstream documentation link, and the decision.

#### Scenario: All nine hosted UIs are documented with upstream sources
- **WHEN** `tests/design/test_design_spec.py` inspects the `"Hosted service UIs"` row and inventory table in `docs/DESIGN.md`
- **THEN** all nine service names appear with non-empty options, HTTP(S) upstream documentation links, and decisions
