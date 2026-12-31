# design-tokens Specification

## Purpose
The design tokens are the one source of the colors, fonts and sizes of every devops-cli artifact. The package reads the built tokens of each theme, and each color token holds the contrast rule that it passes.

## Requirements

### Requirement: The package reads the tokens of each theme
`devops_cli.design.tokens(mode)` SHALL return the base tokens and the tokens of the theme `light` or `dark`, by the CSS variable name without `--`. The light and the dark theme SHALL hold the same names in the token sources, in the flat JSON and in each built CSS file.

#### Scenario: A theme holds the base tokens and its own colors
- **WHEN** a caller reads `tokens("light")` and `tokens("dark")`
- **THEN** each result holds 102 tokens, with `color-bg` `#ffffff` in the light theme and `#151514` in the dark theme

#### Scenario: The themes hold the same names
- **WHEN** the test compares the names of the light and the dark theme in the sources, the flat JSON and each CSS file
- **THEN** each pair holds the same names

### Requirement: Each color token passes its contrast rule
Each contrast rule that a color token declares in `$extensions.devops-cli.contrast` SHALL hold on the built values of each theme. A rule marked `grafana` SHALL also hold on the four Grafana backgrounds.

#### Scenario: Every declared rule passes
- **WHEN** the test computes the WCAG 2.x ratio of each rule in both themes
- **THEN** 43 rules for each theme pass and none fails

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

### Requirement: The docs dark token CSS holds the package dark values
The token build SHALL write docs/assets/css/tokens-dark-docs.css from the config design/sd/dark-docs.json under the selector [data-md-color-scheme="slate"], and that file SHALL hold the same token names and values as src/devops_cli/design/tokens-dark.css.

#### Scenario: The docs dark file and the package dark file
- **WHEN** `uv run devops docs site build --strict` builds the site with `docs/assets/css/tokens-dark-docs.css` and `uv run pre-commit run ast-grep-scan --all-files --hook-stage manual` runs
- **THEN** the dark theme renders under `[data-md-color-scheme="slate"]` using the package dark token values with zero color-literal findings

### Requirement: Each theme holds the tokens of the phosphor layer
The light and the dark token source SHALL hold the colors `color.phosphor`, `color.amber`, `color.screen`, `color.band`, `color.strip` and `color.hole`, the sizes `size.band` and `size.band-period`, the three glow colors of `color.glow` and the two blur radii of `glow.blur`. The base token source SHALL hold `size.feed`. `color.phosphor` and `color.amber` SHALL declare a contrast rule of 4.5:1 on `color.bg`, `color.surface` and `color.screen`. Each glow color SHALL hold its alpha in the token.

#### Scenario: The four colors hold their values in both themes
- **WHEN** a caller reads `color-phosphor`, `color-amber`, `color-screen` and `color-band` of `tokens("light")` and `tokens("dark")`
- **THEN** the light values are `#1d6a3a`, `#875300`, `#ffffff` and `#e8f1e8`, the dark values are `#7ed99b`, `#eeb057`, `#0f1310` and `#090b0a`, and each built CSS file of a theme declares the four names

#### Scenario: The text colors declare three backgrounds
- **WHEN** the test reads the contrast rules of each theme
- **THEN** `color-phosphor` and `color-amber` each declare 4.5 on `color-bg`, `color-surface` and `color-screen`, and `color-screen`, `color-band`, `color-strip` and `color-hole` declare no rule

#### Scenario: The feed width has one value and each band size a value for each theme
- **WHEN** a caller reads `size-feed`, `size-band` and `size-band-period`
- **THEN** the light values are `1.5rem`, `2.4rem` and `4.8rem`, the dark values are `1.5rem`, `1px` and `3px`, and only the base source holds `size.feed`

#### Scenario: The light glow has no effect
- **WHEN** the test reads the glow tokens of the two sources
- **THEN** each glow color holds an `alpha` and the components of `color.phosphor` of its theme, each light alpha and each light blur is zero, and the dark alphas are 0.35, 0.45 and 0.07

### Requirement: The feed strips of a screen panel show only in the light theme
A screen panel SHALL have the feed width `size.feed` in its side padding in both themes. In the dark token source, the alpha of `color.strip` and of `color.hole` SHALL be zero, so the dark theme shows no feed strip, no hole and no perforation line.

#### Scenario: The feed strips have paint on paper and none on glass
- **WHEN** the test reads `color.strip` and `color.hole` of the two sources
- **THEN** the light colors hold the components of `color.screen` and of `color.border` with no alpha, each dark alpha is zero, and the built values are `#ffffff` and `#dcdcd6` in the light theme and `rgba(15, 19, 16, 0)` and `rgba(59, 59, 55, 0)` in the dark theme

#### Scenario: The screen panel draws its feed strips with the strip and hole colors
- **WHEN** the test reads the `padding` and the `background-image` of `.phosphor-screen`
- **THEN** the padding is `var(--space-6) calc(var(--size-feed) + var(--space-4))`, the strip fill reads `var(--color-strip)`, the holes and the perforation line read `var(--color-hole)`, and the image reads no `var(--color-border)` and no `var(--color-screen)`

### Requirement: The one-time intro of the phosphor layer respects reduced motion
`phosphor.css` SHALL hold each animation, each transition and each `@keyframes` block inside one `@media (prefers-reduced-motion: no-preference)` rule, and the intro SHALL need no script.

#### Scenario: No motion rule is outside the query
- **WHEN** the test takes the `prefers-reduced-motion: no-preference` block out of the stylesheet text
- **THEN** the rest holds no `animation`, no `transition` and no `@keyframes`, and the block holds 4 `@keyframes` blocks

### Requirement: The design spec states the phosphor layer as the sources hold it
`docs/DESIGN.md` SHALL state the token count of each source file, the count of the built CSS variables and the count of the contrast rules as `design/tokens/` holds them. Its section "Phosphor layer" SHALL list each token of the layer with its built value in each theme, and SHALL state the rules of the glow, the one-time intro, terminal text with `aria-hidden="true"`, the display size of a hero `h1` and the radius of cards and panels.

#### Scenario: The counts are the counts of the sources
- **WHEN** the test compares the table of the sources and the two count sentences of the spec with `design/tokens/`
- **THEN** the table states 51 tokens for each file, the build sentence states 102 variables, and the check sentence states 43 rules for each theme and 86 in total

#### Scenario: The token table holds the built values
- **WHEN** the test compares the table "Tokens of the layer" with `tokens("light")` and `tokens("dark")`
- **THEN** the table holds the 14 tokens of the layer, each with its light and its dark value

#### Scenario: The section states each changed rule
- **WHEN** the test reads the section "Phosphor layer"
- **THEN** it finds `text-shadow`, `drop-shadow`, `prefers-reduced-motion: no-preference`, `aria-hidden="true"`, `calc(var(--font-size-3xl) * 1.6)` and `radius.sm`

### Requirement: The export command writes the built CSS of the design base
`devops design export --out <dir>` SHALL write `tokens-base.css`, `tokens-light.css`, `tokens-dark.css`, `tokens-dark-explicit.css` and `phosphor.css` from the package data to the directory. With `--check`, the command SHALL write no file, and SHALL exit with code 1 and name each file that is absent or differs from the package data. The command SHALL refuse a target that is a file. `devops_cli.design.phosphor_css()` SHALL return the five files as one text in that order.

#### Scenario: Export writes the five files
- **WHEN** a user runs `devops design export --out <dir>` with a directory that does not exist
- **THEN** the command exits with code 0, and the directory holds the five files with the text of the package data

#### Scenario: The check passes on a current export
- **WHEN** a user runs `devops design export --check --out <dir>` on a directory that an export wrote
- **THEN** the command exits with code 0 and changes no file

#### Scenario: The check names a changed file and a missing file
- **WHEN** `tokens-light.css` of the directory has another text, `phosphor.css` is absent, and a user runs the command with `--check`
- **THEN** the command exits with code 1, its output names `tokens-light.css` and `phosphor.css` and not `tokens-base.css`, and the changed file keeps its text

#### Scenario: A dry run writes no file
- **WHEN** a user runs `devops --dry-run design export --out <dir>`
- **THEN** the command exits with code 0, names the five files and makes no directory

#### Scenario: The check names a file that is not text
- **WHEN** `phosphor.css` of the directory holds bytes that are not UTF-8 text, and a user runs the command with `--check`
- **THEN** the command exits with code 1 and its output names `phosphor.css`

#### Scenario: A target that is a file is refused
- **WHEN** `export_css` gets the path of a file
- **THEN** it raises a `ValidationError` with the code `VALIDATION_ERROR` and the exit code 1 that says the path is not a directory

#### Scenario: Each form of the command refuses a target that is a file
- **WHEN** a user runs the command with the path of a file, also with `--check` and as a dry run
- **THEN** each run exits with code 1, says that the path is not a directory, and leaves the file as it was

#### Scenario: The bundle holds the layers in cascade order
- **WHEN** a caller reads `phosphor_css()`
- **THEN** the text is `tokens-base.css`, `tokens-light.css`, `tokens-dark.css`, `tokens-dark-explicit.css` and `phosphor.css` in that order

### Requirement: Each part of the hero prompt shows after the one-time intro

When the reader allows motion and each animation of the hero prompt has ended, the typed command SHALL have no clipped part, and the cursor and the output line SHALL be opaque. The animation of the output line SHALL put its jump at the start of the step.

#### Scenario: The output line is opaque after the intro in Google Chrome

- **WHEN** Google Chrome loads a page with the stylesheet and a hero prompt with motion allowed, and each animation of the page has finished
- **THEN** the computed opacity of `.phosphor-hero__output` and of `.phosphor-hero__cursor` is `1`, and the clip path of `.phosphor-hero__typed` is `inset(0px 0% 0px 0px)`

#### Scenario: The prompt shows with reduced motion

- **WHEN** Google Chrome loads the same page with reduced motion
- **THEN** the two opacities are `1` and the typed command has no clip path

### Requirement: The gaps of a link card and of a step follow the concept

`phosphor.css` SHALL give the mode of a link-card path a right margin of `space.1`, and the title of a link card and the title of a step a bottom margin of `space.4`. The title of a card that is not a link card SHALL keep a bottom margin of `space.3`.

#### Scenario: The four declarations hold the token values

- **WHEN** the test reads the declarations of `.phosphor-card h3`, `.phosphor-link-card h3`, `.phosphor-steps h3` and `.phosphor-link-card__mode`
- **THEN** the margins are `0 0 var(--space-3)`, `var(--space-4)`, `0 0 var(--space-4)` and `var(--space-1)`

#### Scenario: A long path stays on one line

- **WHEN** Google Chrome draws a link card whose path `drwxr-xr-x retric-ai/github-actions/` has a box of 36.58 ch
- **THEN** the path is one line high, the gap after the mode is 4 px and the title has 16 px below it

### Requirement: The design spec names each part and each variant of the phosphor layer

The row of a component in the table "Components" of `docs/DESIGN.md` SHALL name each part (`__part`) and each variant (`--variant`) that `phosphor.css` holds for the component. The paragraph of the hero frame SHALL name each part of `phosphor-hero`.

#### Scenario: The stylesheet gets a part that the table does not name

- **WHEN** `phosphor.css` holds a selector with a part or a variant that the row of its component does not name
- **THEN** the test of `tests/design` fails and gives the component and the name

### Requirement: The phosphor layer holds the card head, the centered rule and the brand parts

`phosphor.css` SHALL hold `phosphor-card__head` and `phosphor-card__icon` (28 px, stroke in `color.accent`, line-art glow), the variant `phosphor-rule--center`, and `phosphor-menu__logo` (28 px) and `phosphor-menu__accent` (`color.accent`). Each 28 px SHALL be `calc(var(--space-6) + var(--space-1))`.

#### Scenario: Google Chrome draws the parts

- **WHEN** Google Chrome draws a card head, a centered rule and a brand with a logo
- **THEN** the icon and the logo are 28 px by 28 px, the title starts 12 px after the icon with no margin, and the middle of the kicker is the middle of the rule

### Requirement: A steps list can show the number of steps

The variant `phosphor-steps--total` SHALL show the counter and the total, such as `[01/03]`. It SHALL read the total from the custom property `--phosphor-steps-total`, which the page sets to a CSS string. A steps list with no variant SHALL keep the counter `[01]`.

#### Scenario: A page sets no total

- **WHEN** a steps list has no variant and the page sets no `--phosphor-steps-total`
- **THEN** each item shows its counter, such as `[01]`

#### Scenario: A page sets the total

- **WHEN** a steps list has the variant `--total` and `--phosphor-steps-total` is `"03"`
- **THEN** the content of the counter ends with `/03]`

### Requirement: The 88x31 button, the hero heading and the 404 panel have the sizes of the concept

`phosphor.css` SHALL give the mark of an 88x31 button a smallest width of 28 px and its text a largest width of 68 px, each with `box-sizing: border-box`. The text SHALL have `overflow-wrap: anywhere` and the button SHALL have `overflow: hidden`. The `h1` of a hero SHALL have a largest width of 9 times its font size. The screen panel of the 404 page SHALL have `padding-block: var(--space-12)`.

#### Scenario: Google Chrome draws an 88x31 button with two lines of text

- **WHEN** the text of the button is `platform team` and the page is 1280 px wide
- **THEN** the button is 31 px high, the mark is 28 px wide, the text is 68 px wide, the largest width of the hero `h1` is 518.4 px and the panel of the 404 page has 48 px above and below its text

#### Scenario: A word that is longer than a line of an 88x31 button stays in the button

- **WHEN** the text of the button is `observability`
- **THEN** the word breaks, no part of the text is to the right of the button, and the button cuts the text that goes past its box

### Requirement: The line art of a hero has parts for its colors and its filled shapes

`phosphor.css` SHALL hold `phosphor-hero__grid` (stroke `color.border`, `chart.stroke.grid`), `__muted` (stroke `color.fg-muted`), `__accent` (stroke `color.accent`), `__face` (fill `color.screen`), `__dot` (fill `color.phosphor`) and `__led` (fill `color.amber`). A face, a dot and a LED SHALL have no stroke.

#### Scenario: The parts read the token colors

- **WHEN** the test reads the declarations of the six parts
- **THEN** each stroke and each fill is the variable of its token, and the stroke of `__face`, `__dot` and `__led` is `none`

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

### Requirement: Hosted service UI bundles for Argo CD and Gitea
`make design-tokens` SHALL build light (`:root`), dark (`:root`), and auto (class) bundles for `argocd`, and one override bundle for `gitea` scoped to `gitea-light`, `gitea-dark`, and `gitea-auto`, under `src/devops_cli/design/hosted/`. `devops_cli.design.hosted_css(service, mode="auto")` SHALL return the bundle (`"light"`, `"dark"`, `"auto"` for `argocd`; `"auto"` only for `gitea`, raising `ValidationError` otherwise).

#### Scenario: Bundled stylesheets include token layers and service maps
- **WHEN** a caller calls `hosted_css("argocd", "auto")` and `hosted_css("gitea", "auto")`
- **THEN** `argocd` contains base/light `:root` tokens, `:root:has(.theme-dark)` overrides, no `prefers-color-scheme`, and its map; and `gitea` contains base tokens, light/dark/auto `html[data-theme=...]` token rules, and its scoped map with no `@import` or `--is-dark-theme`

#### Scenario: Standalone light and dark stylesheets are built
- **WHEN** `make design-tokens` runs
- **THEN** `src/devops_cli/design/hosted/` contains `-light.css`, `-dark.css`, and `.css` for `argocd`, and only `gitea.css` for `gitea` (no `gitea-light.css` or `gitea-dark.css`)

#### Scenario: Gitea rejects non-auto theme modes
- **WHEN** a caller invokes `hosted_css("gitea", "light")` or `hosted_css("gitea", "dark")`
- **THEN** `hosted_css` raises `ValidationError`

### Requirement: Hosted UI inventory omits a service with no bundle
The design package SHALL list only `argocd` and `gitea` as hosted UIs. `hosted_css` SHALL raise `ValidationError` for every other service name, including `homepage`.

#### Scenario: The hosted UI inventory lists two services
- **WHEN** a caller calls `hosted_css("homepage")`
- **THEN** `hosted_css` raises `ValidationError`, because the inventory holds only `argocd` and `gitea`

### Requirement: The design spec names the Vue start page and no orphan stylesheet
`docs/DESIGN.md` SHALL name the Vue start page of `dan-petty/homelab#1491`, SHALL state that dan-petty/homelab does not use Homepage, and SHALL name no `homepage.css`.

#### Scenario: Design spec checks pass
- **WHEN** `tests/design/test_design_spec.py` reads `docs/DESIGN.md`
- **THEN** the `Start page` row names the Vue start page of `dan-petty/homelab#1491` and states that Homelab does not use Homepage, the `Hosted service UIs` row and the inherited-rule bullet name no `homepage.css`, and the test asserts that `docs/DESIGN.md` names no `homepage.css`

### Requirement: CI compares the committed token outputs with the build
The job `Design Tokens` of `.github/workflows/design-tokens.yml` SHALL run `make design-tokens`, which SHALL delete each token output before it builds the outputs and SHALL delete no hand-written file. The job SHALL then fail when the build changes, adds or removes a file of `docs/assets/css/` or `src/devops_cli/design/`, and when git holds a token output that no config and no `cat` line writes.

#### Scenario: Each difference from the build fails the step
- **WHEN** the test runs the script of the step `Check the Committed Token Outputs` after a build that changes, adds or removes an output
- **THEN** the script exits 1 and its output names the file

#### Scenario: An equal build passes the step
- **WHEN** the test runs the same script after a build that leaves each output as git holds it
- **THEN** the script exits 0

#### Scenario: The build deletes a stale output and no hand-written file
- **WHEN** the test runs the first line of the target `design-tokens` on a copy of the two folders that also holds a token output that no source builds
- **THEN** the line deletes that output and each output of a config or a `cat` line, and it keeps each hand-written file

### Requirement: Argo CD bundle follows the theme class
The bundle `argocd.css` SHALL take its dark tokens and its `color-scheme` from the class `theme-dark` that Argo CD sets on an element of the page, and SHALL NOT read the system theme. A page with no theme class SHALL be light. `argocd-light.css` and `argocd-dark.css` SHALL keep one theme and one `color-scheme`, whatever the class and the system theme are. The icon of an item of the sidebar SHALL have the color of the item.

#### Scenario: Argo CD page has the opposite system theme
- **WHEN** a browser test loads a page inside the layout of Argo CD with each pair of system theme and theme class
- **THEN** the page has `color.bg`, `color.fg` and the color scheme of the theme class, and the page text, the link, the field text, the items of the sidebar and the button have 4.5:1 or more
- **AND** the icon of each item of the sidebar, also of the open page, has the color of the item and 3:1 or more

#### Scenario: Error page has no theme class
- **WHEN** a browser test loads the error page of Argo CD with no theme class and with the dark background that the layout leaves in the style attribute of the body
- **THEN** the text and the link have 4.5:1 or more

#### Scenario: Standalone Argo CD bundle ignores the signals
- **WHEN** a browser test loads `argocd-light.css` and `argocd-dark.css` with each system theme and each theme class
- **THEN** the login panel has `color.bg` and the page has the color scheme of the theme that the file names

### Requirement: Argo CD login page has one ground in each theme
The Argo CD map SHALL give `color.bg` to the panel of the login page and to the word between the two login ways. The fields SHALL be transparent, so that the panel is their ground. Each text of the panel MUST have a WCAG 2.x contrast of 4.5:1 or more in both themes, also under the pointer and with the focus. Each rule SHALL win against the styles of Argo CD that load before the bundle and after it.

#### Scenario: Login page in each pair of themes
- **WHEN** a browser test loads the upstream markup of the login page with each system theme, with the class `theme-light`, `theme-dark` and no class, and with the bundle before, between and after the styles of Argo CD
- **THEN** the panel, the separator word and the fields are on `color.bg` of the theme class, the labels, the field text, the error, the buttons and the links have 4.5:1 or more, and the fields have the color scheme of the theme class
- **AND** the labels and the separator word have `color.fg-muted`, and the line of the separator has `color.border`

#### Scenario: Theme changes after the browser filled the fields
- **WHEN** a browser test forces the state `:autofill` on the fields and then changes the theme class immediately, in each direction
- **THEN** each field is on `color.bg` of the new theme, and its text has 4.5:1 or more

### Requirement: Argo CD login page shows the pointer and the keyboard focus
A button of the login page under the pointer SHALL have `color.bg` on `color.fg`. A link or a button with the keyboard focus SHALL have an outline with 3:1 or more on the panel.

#### Scenario: Pointer and keyboard focus on the login page
- **WHEN** the browser test puts the pointer on each button and the focus on each link and button of the login page
- **THEN** the button under the pointer has `color.bg` on `color.fg`, and the focused element has an outline of 2 px or more with 3:1 or more on the panel

### Requirement: The component stylesheet of the phosphor layer holds no literal value
`phosphor.css` SHALL hold one class with the prefix `phosphor-` for each component of the table "Components" of `docs/DESIGN.md`, and the hero frame `phosphor-hero`. Each selector SHALL start at such a class. Each declaration SHALL take its times and colors from token variables, and its lengths from them or from the line height (`lh`). Only a rule for forced colors SHALL name a system color. Each `@media` rule SHALL be a breakpoint width, the reduced-motion query or the forced-colors query.

#### Scenario: The stylesheet holds the 15 components
- **WHEN** the test compares the blocks of the classes of the stylesheet with the table "Components"
- **THEN** the table holds 15 classes, the stylesheet holds each of them, and its one other block is `phosphor-hero`

#### Scenario: The stylesheet reads only variables
- **WHEN** the test reads each declaration of the stylesheet
- **THEN** no value holds a number with a time unit or with a length unit that is not `lh`, no `var()` reads an unknown variable, and the text holds no `color-mix(`

#### Scenario: A system color is only for forced colors
- **WHEN** the test reads each declaration that names a system color
- **THEN** each of them is inside the `@media (forced-colors: active)` rule

#### Scenario: The media rules are the breakpoints and the queries of the reader
- **WHEN** the test reads the prelude of each `@media` rule
- **THEN** the preludes are `(min-width: 40rem)`, `(min-width: 75rem)`, `(prefers-reduced-motion: no-preference)` and `(forced-colors: active)`

#### Scenario: The hero heading and the panels take token values
- **WHEN** the test reads the declarations of `.phosphor-hero h1`, `.phosphor-card`, `.phosphor-screen` and `.phosphor-facts > div`
- **THEN** the `h1` has `calc(var(--font-size-3xl) * 1.6)` from 75rem, and each of the three boxes has the radius `var(--radius-sm)`

#### Scenario: The glow reads the glow tokens
- **WHEN** the test reads each `text-shadow` and the `filter` of `.phosphor-hero__art`
- **THEN** each text glow is `0 0 var(--glow-blur-text) var(--color-glow-text)`, and the filter is `drop-shadow(0 0 var(--glow-blur-art) var(--color-glow-art))`

### Requirement: The phosphor layer holds the parts of a page with service status and metrics
`phosphor.css` SHALL hold `phosphor-card__status` on the top border of a card, `phosphor-card__metrics`, `phosphor-status`, `phosphor-table` and `phosphor-field`. In both themes, each text of the parts MUST have a WCAG 2.x contrast of 4.5:1 or more, and the border of a field MUST have 3:1 or more. A long word SHALL stay in its card. A status mark SHALL keep its color on a `p` in a card and in a step. The table SHALL follow the rules T2 to T4 and T7 of `docs/DESIGN.md`.

#### Scenario: Google Chrome draws the parts in each theme
- **WHEN** a browser test draws the parts at 1280 px and at 400 px in the light and in the dark theme
- **THEN** the middle of the status is on the top border of its card, and each text and each field border has its contrast
- **AND** a status of three lines with a word longer than the card stays above the title and ends `space.4` before the right edge of the card
- **AND** a status mark on a `p` with `role="alert"` has the color of its state in a card and in a step
- **AND** the header of the table has a 2 px rule, a row has a 1 px rule, and a number aligns right with `tabular-nums`
- **AND** at 400 px the table scrolls in its box, the page does not scroll to the side, and the word of a status in a cell is on one line with the baseline of its row

### Requirement: The status mark has one form in the phosphor layer and in the reports
`phosphor-status` SHALL have the box, the text and the status colors of the `.status-mark` of `report.css`. `docs/DESIGN.md` SHALL give the five shapes of the report template. The state "Not known" SHALL have a dashed circle in the neutral color of the state Info. The `.status-mark` of the web bundle SHALL have the same color for each of the five states.

#### Scenario: The two status marks are compared
- **WHEN** the test compares the declarations of `phosphor-status` and of `.status-mark`, and the shapes of `docs/DESIGN.md` and of `report.html.j2`
- **THEN** the display, the alignment, the gap, the font, the size, the line height, the colors of the five states and the five shapes are equal

### Requirement: A menu item reads its selected state from the ARIA attribute
`phosphor-menu__item` SHALL show no browser style on a button, and a link and a button SHALL have the same height. It SHALL show inverse video with `aria-pressed="true"` and with an `aria-current` that is not `false`.

#### Scenario: Links and buttons in each state
- **WHEN** a browser test draws a button with no state, with `aria-pressed` `false` and `true`, and a link with `aria-current` `false` and `page`, in both themes
- **THEN** only the button with `true` and the link with `page` have `color.bg` on `color.fg`, and each button has no border and the font of the menu
- **AND** a link and a button in a list have the same height of 24 px or more on a page with no reset of the box model
- **AND** a button, a selected item, a field and the scroll box of a table with the keyboard focus have a 2 px outline in `color.focus`

### Requirement: A meter takes its value and its color from its attributes
`phosphor-meter` SHALL be the class of a `<meter>`. The length and the region of the value SHALL come from the attributes `value`, `low`, `high` and `optimum`, with no style attribute. The meter SHALL have the width of its container and the height `space.1`. The three regions SHALL have `color.status.ok`, `color.status.warn` and `color.status.error`, each with 3:1 or more on the page and on the track.

#### Scenario: Google Chrome draws three regions
- **WHEN** a browser test draws meters with the values 38, 75 and 93, `low="70"`, `high="85"` and `optimum="0"` in both themes
- **THEN** the length of each value is its part of the track, the colors are the colors of OK, Warn and Fail, and each has 3:1 or more
- **AND** each meter is as wide as its container and 4 px high

#### Scenario: Each browser engine has its rules
- **WHEN** the test reads the rules of the pseudo-elements of Chromium, WebKit and Firefox
- **THEN** each region has its status color in each engine, and `CanvasText` with forced colors

### Requirement: The parts stay readable with forced colors
With `forced-colors: active`, a selected menu item SHALL have a ground of 3:1 or more on the page, and its focus outline SHALL have a system color. A meter SHALL show its value and a line around its track. A status SHALL keep its shape and its word.

#### Scenario: Google Chrome emulates forced colors
- **WHEN** a browser test draws the parts with forced colors in each scheme of the system and with each theme that the page sets
- **THEN** the selected items, the value and the line of a meter have 3:1 or more on the page, and the shape and the word of each status have 4.5:1 or more
- **AND** the focus outline of a selected item has the text color of the system, and the track of a meter has the ground of the page

### Requirement: Argo CD layout pages show keyboard focus and readable form labels

The Argo CD map SHALL give each link and button with keyboard focus a solid outline of `color.focus`, outside by default. It SHALL be inside for row links and sidebar items, as in upstream. It SHALL also be inside for breadcrumbs, status panel links and application links of the resources table. A focused button SHALL be above the next button. A form label SHALL have `color.fg-muted`, and `color.accent` while its field has focus. Source and revision fields SHALL keep the upstream label colors.

#### Scenario: Focus outline in the Argo CD layout
- **WHEN** a browser test puts the focus on each kind of link and button of the layout, in each theme
- **THEN** the pixels of each side show the outline at its full width of 2 px, on 90 % or more of the length
- **AND** on each side, the outline has 3:1 or more against a color next to it
- **AND** the outline is inside for the breadcrumb, the link of the status panel and the application link of the resources table
- **AND** the links are the revision link, a row link, a breadcrumb, an application link, the sidebar items, a page link and a text link
- **AND** they also hold a link with one digit, a link with only an icon and a link that holds a button
- **AND** the buttons are a toolbar button with a disabled button after it, the log out button and a filled button

#### Scenario: Content of a link or button with an outside outline
- **WHEN** the browser test puts the focus on each link and button that has an outside outline, in each theme
- **AND** it leaves out the split button, because its corners are round
- **THEN** its box has the same pixels with the outline and with a transparent outline

#### Scenario: Mouse click in the Argo CD layout
- **WHEN** the browser test clicks each of these links and buttons of the layout
- **THEN** the element, or the button that it holds, has the focus and no outline

#### Scenario: Form label in each order of the styles
- **WHEN** a browser test loads an upstream field and text area, with the bundle before, between and after the styles of Argo CD
- **THEN** in each theme, the label has `color.fg-muted` at rest and `color.accent` while its field has the focus, each with 4.5:1 or more

### Requirement: Argo CD buttons are readable in each state

The Argo CD map SHALL give each enabled button of the class `argo-button` `color.bg` on `color.accent` with the focus. Under the pointer, it SHALL have `color.bg` on `color.fg`. A filled button and a clear button of the filters SHALL have `color.bg` on `color.accent` at rest. A pod log toggle that is on and a regex button with an invalid pattern SHALL keep the upstream colors in each state.

#### Scenario: Text of each button in each state
- **WHEN** a browser test puts the focus on each kind of button, puts the pointer on it and presses it
- **AND** it does this in each theme, with the bundle before and after the styles of Argo CD
- **THEN** the text and the ground have the tokens of the state, and the contrast is 4.5:1 or more
- **AND** at rest the same is true with the bundle after the styles of Argo CD
- **AND** the menu button of a row and the chat link keep the upstream colors at rest

#### Scenario: Buttons with upstream colors
- **WHEN** the browser test does the same with a pod log toggle that is on and a regex button with an invalid pattern
- **THEN** the colors of each button are the same as at rest

### Requirement: Argo CD split buttons are readable in each state

An enabled split button of Argo CD SHALL have `color.bg` on `color.accent` at rest and with the focus. Under the pointer, it SHALL have `color.bg` on `color.fg`. A half with the keyboard focus SHALL have a ring of `color.bg` on each side of its outline. A disabled split button SHALL keep the upstream colors in each state.

#### Scenario: Text of each half in each state
- **WHEN** the browser test does the same with each half of an enabled split button
- **THEN** the text and the ground have the tokens of the state, and the contrast is 4.5:1 or more

#### Scenario: Disabled split button
- **WHEN** the browser test does the same with each half of a disabled split button
- **THEN** the colors of each half are the same as at rest

#### Scenario: Focus outline between the halves
- **WHEN** a browser test puts the focus on each half, in each theme
- **THEN** the pixels show the outline on each side with a straight part, also on the side of the other half
- **AND** on each of these sides, the outline has 3:1 or more against a color next to it

### Requirement: Argo CD links are readable in each state

A plain link of Argo CD SHALL have `color.accent` in each state. The rule SHALL name the surfaces that hold plain links. A breadcrumb, the log out button and a link to an application SHALL have `color.accent` in each state. The items of the sidebar, the status links, the notices, the banners, the tabs and the table cells SHALL keep their colors.

#### Scenario: Text of each link in each state
- **WHEN** the browser test does the same with a plain link in each surface that the rule names
- **AND** it does the same with the breadcrumb, the log out button and the links to an application
- **THEN** the text has `color.accent`, and the contrast is 4.5:1 or more

#### Scenario: Links with colors of their own
- **WHEN** the browser test does the same with two sidebar items, a notice, a status link, a tab and a table cell
- **THEN** the colors of each link are the same as at rest

### Requirement: Argo CD menus follow the theme

A menu of Argo CD SHALL have `color.bg` with a line of `color.border-strong` around it, and lines of `color.border` between its items. An item SHALL have `color.fg`, and a disabled item `color.fg-muted`. The ground of an item with the focus or under the pointer SHALL be `color.surface`.

#### Scenario: Text of each menu item in each state
- **WHEN** the browser test does the same with an item, a disabled item, an item of the application menu and the label of a filter
- **THEN** the text and the ground have the tokens of the state, and the contrast is 4.5:1 or more

#### Scenario: Lines of a menu
- **WHEN** a browser test opens a menu in each theme
- **THEN** the line around it has `color.border-strong`, and the line below an item and below a disabled item has `color.border`

### Requirement: Each ground behind text is quiet
`color.bg`, `color.surface`, `color.screen` and `color.band` SHALL have an OKLCh chroma of 0.02 or less in each theme.

#### Scenario: The grounds are measured
- **WHEN** the test converts the four built colors of the light and of the dark theme to OKLCh
- **THEN** no chroma is more than 0.02

### Requirement: A green-bar band is one line of the text of its panel

In the light theme, a band of `phosphor-screen` SHALL have the height of one line of the text of the panel, and the gap after it the same height. The first band SHALL start at the first line. `size.band` and `size.band-period` SHALL limit the two heights, so the scan lines of the dark theme keep the height of the tokens.

#### Scenario: Google Chrome draws a code block of a docs site

- **WHEN** Google Chrome opens a page with a code block at 400 px and at 1280 px in the light color scheme
- **THEN** the height of a band is a whole number of lines of the code, the distance between two bands is two times the height, and the first band starts at the top of the first line

### Requirement: The export command writes the stylesheet of one hosted service
`devops design export --service <service> --out <dir>` SHALL write `<service>.css` with the bytes of the package data to the directory, and no other file. The option SHALL take each service of `HOSTED_UIS`. With `--check`, the command SHALL compare that file only.

#### Scenario: A service export passes its check
- **WHEN** a user runs the command with `--service argocd` or `--service gitea` on a directory that does not exist, and then the same command with `--check`
- **THEN** each run exits with code 0, and the directory holds only `<service>.css` with the bytes of the package data

#### Scenario: The check names a stylesheet with one other byte
- **WHEN** one byte of `<service>.css` differs from the package data, and a user runs the command with `--service <service> --check`
- **THEN** the command exits with code 1, names the file, gives the export command with `--service <service>`, and leaves the file as it was

#### Scenario: A dry run of a service export writes no file
- **WHEN** a user runs `devops --dry-run design export --service argocd --out <dir>`
- **THEN** the command exits with code 0, names `argocd.css` as the one file and makes no directory

#### Scenario: A service with no stylesheet is refused
- **WHEN** a user runs the command with `--service grafana`
- **THEN** the command exits with code 2, names `argocd` and `gitea`, and writes no file
