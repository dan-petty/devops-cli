## ADDED Requirements

### Requirement: Hosted service UI bundles hold the phosphor color variables
Each bundle of `src/devops_cli/design/hosted/` that `devops_cli.design.hosted_css` returns SHALL declare the nine color variables of the phosphor layer (`--color-phosphor`, `--color-amber`, `--color-screen`, `--color-band`, `--color-strip`, `--color-hole`, `--color-glow-text`, `--color-glow-art` and `--color-glow-screen`) with the built value of each theme that the bundle serves.

#### Scenario: Hosted bundles hold the phosphor variables
- **WHEN** a test reads `hosted_css("argocd", "auto")`, `hosted_css("argocd", "light")`, `hosted_css("argocd", "dark")`, `hosted_css("gitea")` and `hosted_css("homepage")`
- **THEN** each bundle holds each of the nine variables with the value of `devops_cli.design.tokens(theme)` for each theme that it serves

### Requirement: Hosted service UI maps hold the phosphor colors
Each map of `src/devops_cli/design/css/hosted/` SHALL give `color.phosphor` to the selected item of a navigation. The Gitea map SHALL put `color.screen` behind the console and the code view, and SHALL set each console variable of Gitea to a token. No map SHALL read another color of the phosphor layer. Each pair of text and background of these entries MUST have a WCAG 2.x contrast of 4.5:1 or more in both themes.

#### Scenario: Hosted map holds the phosphor entries
- **WHEN** a test reads each map under `src/devops_cli/design/css/hosted/`
- **THEN** of the nine colors of the layer, the Argo CD map and the Homepage map read `color.phosphor` only, and the Gitea map reads `color.phosphor` for the open tab and `color.screen` for `--color-console-bg` and `--color-code-bg` only

#### Scenario: The selected item shows the phosphor color after an upstream rule
- **WHEN** a browser test loads each bundle, then the rule of the upstream stylesheet that colors the selected item, in the light and in the dark theme
- **THEN** the open page of the Argo CD sidebar, the open tab of Gitea and the selected tab of Homepage have the computed color `color.phosphor` of that theme, and the items of Argo CD and of Homepage have the background of their map

#### Scenario: Each phosphor pair of a hosted map passes contrast
- **WHEN** `tests/design/test_contrast.py` reads the pairs of text and background that the phosphor entries of the three maps set
- **THEN** it finds 12 pairs, and each pair has 4.5:1 or more in the light and in the dark theme

### Requirement: The design spec states the phosphor colors of the hosted maps
The section "Hosted service UIs" of `docs/DESIGN.md` SHALL name the upstream option of Argo CD, Gitea and Homepage, and SHALL hold a table with one row for each of the nine colors of the phosphor layer and one column for each of the three UIs. A cell SHALL name the part of the UI that shows the color, or `-` when no part shows it.

#### Scenario: Docs section lists the phosphor colors
- **WHEN** a test reads the section "Hosted service UIs" of `docs/DESIGN.md` and each map
- **THEN** the section names `ui.cssurl`, `header.tmpl` and `custom.css`, the rows of the table are the nine colors of the layer, and each map reads the colors of its column and no other color of the layer
