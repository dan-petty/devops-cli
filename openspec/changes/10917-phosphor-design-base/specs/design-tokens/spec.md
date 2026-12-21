## MODIFIED Requirements

### Requirement: The package reads the tokens of each theme
`devops_cli.design.tokens(mode)` SHALL return the base tokens and the tokens of the theme `light` or `dark`, by the CSS variable name without `--`. The light and the dark theme SHALL hold the same names in the token sources, in the flat JSON and in each built CSS file.

#### Scenario: A theme holds the base tokens and its own colors
- **WHEN** a caller reads `tokens("light")` and `tokens("dark")`
- **THEN** each result holds 100 tokens, with `color-bg` `#ffffff` in the light theme and `#151514` in the dark theme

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

## ADDED Requirements

### Requirement: Each theme holds the tokens of the phosphor layer
The light and the dark token source SHALL hold the colors `color.phosphor`, `color.amber`, `color.screen` and `color.band`, the sizes `size.feed`, `size.band` and `size.band-period`, the glow colors `color.glow.text`, `color.glow.art` and `color.glow.screen`, and the blur radii `glow.blur.text` and `glow.blur.art`. `color.phosphor` and `color.amber` SHALL declare a contrast rule of 4.5:1 on `color.bg`, `color.surface` and `color.screen`. Each glow color SHALL hold its alpha in the token.

#### Scenario: The four colors hold their values in both themes
- **WHEN** a caller reads `color-phosphor`, `color-amber`, `color-screen` and `color-band` of `tokens("light")` and `tokens("dark")`
- **THEN** the light values are `#1d6a3a`, `#875300`, `#ffffff` and `#e8f1e8`, the dark values are `#7ed99b`, `#eeb057`, `#0f1310` and `#090b0a`, and each built CSS file of a theme declares the four names

#### Scenario: The text colors declare three backgrounds
- **WHEN** the test reads the contrast rules of each theme
- **THEN** `color-phosphor` and `color-amber` each declare 4.5 on `color-bg`, `color-surface` and `color-screen`, and `color-screen` and `color-band` declare no rule

#### Scenario: Each size has a value for each theme
- **WHEN** a caller reads `size-feed`, `size-band` and `size-band-period`
- **THEN** the light values are `1.5rem`, `2.4rem` and `4.8rem`, and the dark values are `0rem`, `1px` and `3px`

#### Scenario: The light glow has no effect
- **WHEN** the test reads the glow tokens of the two sources
- **THEN** each glow color holds an `alpha` and the components of `color.phosphor` of its theme, each light alpha and each light blur is zero, and the dark alphas are 0.35, 0.45 and 0.07

### Requirement: The component stylesheet of the phosphor layer reads only token variables
`src/devops_cli/design/css/phosphor.css` SHALL hold one class with the prefix `phosphor-` for each component of the table "Components" of `docs/DESIGN.md`, and the hero frame `phosphor-hero`. Each selector SHALL start at a class of the layer. Each declaration SHALL take its lengths, times and colors from token variables. Each `@media` rule SHALL be a breakpoint width or the reduced-motion query.

#### Scenario: The stylesheet holds the 11 components
- **WHEN** the test compares the blocks of the classes of the stylesheet with the table "Components"
- **THEN** the table holds 11 classes, the stylesheet holds each of them, and its one other block is `phosphor-hero`

#### Scenario: The stylesheet reads only variables
- **WHEN** the test reads each declaration of the stylesheet
- **THEN** no value holds a number with a length unit or a time unit, no `var()` reads an unknown variable, and the text holds no `color-mix(`

#### Scenario: The media rules are the breakpoints and the motion query
- **WHEN** the test reads the prelude of each `@media` rule
- **THEN** the preludes are `(min-width: 40rem)`, `(min-width: 75rem)` and `(prefers-reduced-motion: no-preference)`

#### Scenario: The hero heading and the panels take token values
- **WHEN** the test reads the declarations of `.phosphor-hero h1`, `.phosphor-card`, `.phosphor-screen` and `.phosphor-facts > div`
- **THEN** the `h1` has `calc(var(--font-size-3xl) * 1.6)` from 75rem, and each of the three boxes has the radius `var(--radius-sm)`

#### Scenario: The glow reads the glow tokens
- **WHEN** the test reads each `text-shadow` and the `filter` of `.phosphor-hero__art`
- **THEN** each text glow is `0 0 var(--glow-blur-text) var(--color-glow-text)`, and the filter is `drop-shadow(0 0 var(--glow-blur-art) var(--color-glow-art))`

### Requirement: The one-time intro of the phosphor layer respects reduced motion
`phosphor.css` SHALL hold each animation, each transition and each `@keyframes` block inside one `@media (prefers-reduced-motion: no-preference)` rule, and the intro SHALL need no script.

#### Scenario: No motion rule is outside the query
- **WHEN** the test takes the `prefers-reduced-motion: no-preference` block out of the stylesheet text
- **THEN** the rest holds no `animation`, no `transition` and no `@keyframes`, and the block holds 4 `@keyframes` blocks

### Requirement: The design spec states the phosphor layer as the sources hold it
`docs/DESIGN.md` SHALL state the token count of each source file, the count of the built CSS variables and the count of the contrast rules as `design/tokens/` holds them. Its section "Phosphor layer" SHALL list each token of the layer with its built value in each theme, and SHALL state the rules of the glow, the one-time intro, terminal text with `aria-hidden="true"`, the display size of a hero `h1` and the radius of cards and panels.

#### Scenario: The counts are the counts of the sources
- **WHEN** the test compares the table of the sources and the two count sentences of the spec with `design/tokens/`
- **THEN** the table states 50 tokens for each file, the build sentence states 100 variables, and the check sentence states 43 rules for each theme and 86 in total

#### Scenario: The token table holds the built values
- **WHEN** the test compares the table "Tokens of the layer" with `tokens("light")` and `tokens("dark")`
- **THEN** the table holds the 12 tokens of the layer, each with its light and its dark value

#### Scenario: The section states each changed rule
- **WHEN** the test reads the section "Phosphor layer"
- **THEN** it finds `text-shadow`, `drop-shadow`, `prefers-reduced-motion: no-preference`, `aria-hidden="true"`, `calc(var(--font-size-3xl) * 1.6)` and `radius.sm`

### Requirement: The export command writes the built CSS of the design base
`devops design export --out <dir>` SHALL write `tokens-base.css`, `tokens-light.css`, `tokens-dark.css`, `tokens-dark-explicit.css` and `phosphor.css` from the package data to the directory. With `--check`, the command SHALL write no file, and SHALL exit with code 1 and name each file that the directory lacks or holds with another text than the package data. `devops_cli.design.phosphor_css()` SHALL return the five files as one text in that order.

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

#### Scenario: A target that is a file is refused
- **WHEN** `export_css` gets the path of a file
- **THEN** it raises a `DevOpsCLIError` that says the path is not a directory

#### Scenario: The bundle holds the layers in cascade order
- **WHEN** a caller reads `phosphor_css()`
- **THEN** the text holds the four token files in cascade order and ends with `phosphor.css`
