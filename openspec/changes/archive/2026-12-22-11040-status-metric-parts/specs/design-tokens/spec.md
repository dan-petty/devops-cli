## REMOVED Requirements

### Requirement: The component stylesheet of the phosphor layer reads only token variables
**Reason**: The layer has 15 components and a second query of the reader. The requirement "The component stylesheet of the phosphor layer holds no literal value" replaces it.
**Migration**: None. A page that uses the layer changes nothing.

## ADDED Requirements

### Requirement: The component stylesheet of the phosphor layer holds no literal value
`src/devops_cli/design/css/phosphor.css` SHALL hold one class with the prefix `phosphor-` for each component of the table "Components" of `docs/DESIGN.md`, and the hero frame `phosphor-hero`. Each selector SHALL start at a class of the layer. Each declaration SHALL take its lengths, times and colors from token variables. Only a declaration for forced colors SHALL name a system color. Each `@media` rule SHALL be a breakpoint width, the reduced-motion query or the forced-colors query.

#### Scenario: The stylesheet holds the 15 components
- **WHEN** the test compares the blocks of the classes of the stylesheet with the table "Components"
- **THEN** the table holds 15 classes, the stylesheet holds each of them, and its one other block is `phosphor-hero`

#### Scenario: The stylesheet reads only variables
- **WHEN** the test reads each declaration of the stylesheet
- **THEN** no value holds a number with a length unit or a time unit, no `var()` reads an unknown variable, and the text holds no `color-mix(`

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
`phosphor-status` SHALL have the box, the text and the status colors of the `.status-mark` of `report.css`. `docs/DESIGN.md` SHALL give the four shapes of the report template.

#### Scenario: The two status marks are compared
- **WHEN** the test compares the declarations of `phosphor-status` and of `.status-mark`, and the shapes of `docs/DESIGN.md` and of `report.html.j2`
- **THEN** the display, the alignment, the gap, the font, the size, the line height, the four colors and the four shapes are equal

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
