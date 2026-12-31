## ADDED Requirements

### Requirement: A green-bar band is one line of the text of its panel

In the light theme, a band of `phosphor-screen` SHALL have the height of one line of the text of the panel, and the gap after it the same height. The first band SHALL start at the first line. `size.band` and `size.band-period` SHALL limit the two heights, so the scan lines of the dark theme keep the height of the tokens.

#### Scenario: Google Chrome draws a code block of a docs site

- **WHEN** Google Chrome opens a page with a code block at 400 px and at 1280 px in the light color scheme
- **THEN** the height of a band is a whole number of lines of the code, the distance between two bands is two times the height, and the first band starts at the top of the first line

## MODIFIED Requirements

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
