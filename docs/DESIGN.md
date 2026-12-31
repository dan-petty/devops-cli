# Design spec

This spec sets the look of every devops-cli artifact: the docs site, the README and the generated docs, the Grafana dashboards, the start page, the reports, the HTML artifacts of agents, the charts, the Mermaid diagrams, the terminal output and the Markdown of issues and pull requests. One set of design tokens holds the values. [ADR 0024](adr/0024-the-project-owns-its-design-tokens-in-the-dtcg-format-and-style-dictionary-builds-them.md) records the base and the pipeline. The section [Rules for each target](#rules-for-each-target) names the issue of each target.

## Base and influence

- **Tokens.** The project owns its tokens in the W3C Design Tokens (DTCG) format 2025.10. The values come from open specs.
- **Layout.** The layout model of Tufte CSS 1.9.0: a reading column, margin notes and wide figures.
- **Look.** Measured traits of the Google SRE books and of sre.google: an editorial, calm page that holds much information, with much white space. Headings have the regular weight. The reading text is 18 px on a 28.8 px line. Tables are rules and measured numbers. A caption "Figure N-M." is below each figure, and a caption "Table N-M." is above each table. Diagrams use few colors.
- **Page frame.** The [phosphor layer](#phosphor-layer) adds the look of the concept "phosphor session" to the frame of a page. The light theme shows a paper teletype printout, and the dark theme shows a phosphor CRT. Charts, tables and dashboards keep the look of this section.
- **Drawings and facts.** dan-petty/technoscaper gives the [drawing rules](#drawing-rules), the [fact rules](#fact-rules) and the [page rules](#page-rules), and it draws the pictures. The page frame stays the phosphor layer.
- **Practice.** The SRE practice ([the SRE guideline](guidelines/sre.md)) gives the dashboard and report patterns: the SLO panel, the error budget, the multiwindow burn rate with one page line for each window, the four golden signals, toil, capacity and the postmortem outline.
- **Type.** The Adobe Source family (OFL-1.1): Source Serif 4, Source Sans 3 and Source Code Pro.
- **Not used.** The colors of the Google logo, Google marks and logos, and the Google Sans and Product Sans fonts. No artifact looks like a Google product or page.

## Token pipeline

### Sources

`design/tokens/` holds three token files in the DTCG format 2025.10. Each file has the `$schema` `https://www.designtokens.org/schemas/2025.10/format.json`. No file refers to another file.

| File | Tokens | Holds |
| :--- | ---: | :--- |
| `base.tokens.json` | 51 | Fonts, sizes, spacing, widths, breakpoints, radii, motion, chart strokes, and the two categorical colors that are the same in both themes |
| `light.tokens.json` | 51 | The colors of the light theme, and the band sizes and the glow of the [phosphor layer](#phosphor-layer) |
| `dark.tokens.json` | 51 | The tokens of the dark theme, with the same names as the light theme |

Each color token holds its contrast rule in `$extensions.devops-cli.contrast`: `on` names the backgrounds, and `min` is the lowest WCAG 2.x ratio. A rule with `grafana: true` also holds on the four Grafana backgrounds `#ffffff`, `#f4f5f5`, `#181b1f` and `#111217`.

### Build

Style Dictionary, at the version of the devtools image, builds the tokens. `make design-tokens` runs one build for each config of `design/sd/` and `design/sd/hosted/`. Each config sets `log.warnings` to `"error"`, uses the transform group `css`, and uses only the built-in formats `css/variables` (with `outputReferences: true`) and `json/flat`. The group `web` is not used, because it writes `0.5rem` as `0.5px` in `json/flat`. For hosted service UIs with a custom CSS option, the build also combines each Style Dictionary token output under `src/devops_cli/design/hosted/` with its token-only map under `src/devops_cli/design/css/hosted/`.

| Config | Source | Selector | Outputs |
| :--- | :--- | :--- | :--- |
| `base.json` | `base.tokens.json` | `:root` | `tokens-base.css`, `tokens-base.json` |
| `light.json` | `light.tokens.json` | `:root` | `tokens-light.css`, `tokens-light.json` |
| `dark.json` | `dark.tokens.json` | `@media (prefers-color-scheme: dark)` with `:root:not([data-theme="light"])` | `tokens-dark.css`, `tokens-dark.json` |
| `dark-explicit.json` | `dark.tokens.json` | `:root[data-theme="dark"]` | `tokens-dark-explicit.css` |
| `dark-docs.json` | `dark.tokens.json` | `[data-md-color-scheme="slate"]` | `docs/assets/css/tokens-dark-docs.css` only |

The build writes each CSS file to `docs/assets/css/` for the docs site, because the site build does not run Style Dictionary. It writes each CSS file and each JSON file to `src/devops_cli/design/` as package data. `src/devops_cli/design/css/` holds the hand-written CSS of the package, which reads only token variables. The outputs are in git. Do not edit an output by hand. The build gives 102 CSS variables: 51 base and 51 for each theme. The two Argo CD configs hold one more token in their own file, `color-scheme`, which gives `light` or `dark` to the native controls.

A page selects its theme with the CSS files: `tokens-light.css` on `:root`, `tokens-dark.css` when the system theme is dark and the page sets no `data-theme="light"`, and `tokens-dark-explicit.css` when the page sets `data-theme="dark"`. Set `color-scheme` with the theme, so that form controls and scroll bars agree. The docs site loads `tokens-dark-docs.css` in place of the two dark files: the theme of the docs site sets `data-md-color-scheme` on the body element and never sets `data-theme`, so the docs dark file takes the slate selector of the body element and holds no `:root`.

### Install style dictionary

The devtools image holds Style Dictionary in `/usr/local/bin`, and `npm/package-lock.json` of dan-petty/devtools pins it with each package that it needs (#8137). The devcontainer builds from that image, and the CI job "Design Tokens" runs in it. `make design-tokens` runs `style-dictionary` from `PATH`. On another host, run the target in the image that `design-tokens.yml` names, or set `STYLE_DICTIONARY` to a copy of the version in that image.

Renovate moves the image pin of `design-tokens.yml`, and the CI job "Design Tokens" fails when the new version changes an output (#4777).

### Read the tokens in Python

`devops_cli.design.tokens(mode)` gives the tokens of the theme `light` or `dark`: the base tokens and the tokens of the theme, by the CSS variable name without `--`, such as `color-bg` or `breakpoint-md`. The module also holds the dash patterns of chart lines (`SERIES_DASHES` and `REFERENCE_DASH`), because DTCG has no token type for them.

### Change a token

1. Edit the token in `design/tokens/`. A token in a theme file needs the same name in the other theme file. Give a color the same value in `components` and in `hex`: the build reads only `components`. A color that is not opaque holds its `alpha` next to `components`, and its `hex` holds no alpha.
2. Run `make design-tokens`.
3. Run `uv run pytest tests/design`.
4. Commit the source and the outputs together.

### Checks

- **The CI job "Design Tokens"** in `.github/workflows/design-tokens.yml` starts on a pull request that changes a file of its native `on.pull_request.paths` filter: `design/`, `src/devops_cli/design/`, `docs/assets/css/`, `.github/labels.yml`, the `Makefile` or `.github/workflows/design-tokens.yml`. It runs in the devtools image (no `npm ci` step), runs `make design-tokens`, fails when the build changes, adds or removes a file of `docs/assets/css/` or `src/devops_cli/design/`, and runs `tests/design`. It takes less than 1 minute. `make design-tokens` deletes the outputs before it builds them. The job thus also fails for a committed output that no config and no `cat` line of the target writes. When the build stops part-way or finds no `style-dictionary`, `make` prints the error and gives a non-zero exit code, and outputs are missing. To get them back, run `git restore 'docs/assets/css/tokens-*' 'src/devops_cli/design/tokens-*' 'src/devops_cli/design/hosted/*'`.
- **`tests/design`** checks with coloraide:
  1. The light and the dark theme hold the same names in the sources, in the flat JSON and in each CSS file.
  2. The `hex` of each source color is the color of its `components`.
  3. Each contrast rule holds in both themes: 43 rules for each theme, 86 in total.
  4. The categorical colors pass the gates of [Categorical colors](#categorical-colors).
  5. The sequential ramp has a monotonic lightness (`L*`), and the diverging ramp is red at step 1 and blue at step 9 in both themes.
  6. Each width in an `@media` rule of this spec, of the CSS of the package and of the docs theme CSS is `breakpoint.md` or `breakpoint.lg`.
  7. The dash patterns of the package are the patterns of [Line patterns](#line-patterns).
  8. The token counts of this spec are the counts of the sources, and the table of [Tokens of the layer](#tokens-of-the-layer) holds the built values.
  9. `css/phosphor.css` holds the class of each component of [Components](#components) and the hero frame, and [Components](#components) names each part and each variant of the file. It reads only token variables and the system colors of forced colors, holds no length and no time as a literal, and holds each animation inside `prefers-reduced-motion: no-preference`. The status mark has the form and the shapes of the status mark of a report. In Google Chrome, the parts of a service page keep their contrast in both themes, and they stay readable with forced colors.
  10. Each hosted bundle holds the nine color variables of the phosphor layer. Each hosted map reads the colors of its column of [Phosphor colors of the hosted maps](#phosphor-colors-of-the-hosted-maps) and no other color of the layer. Each pair of text and background of these entries has 4.5:1 or more in both themes.
  11. No `|` cuts a table row of this spec. GitHub starts a new cell at a `|` in a code span, and rumdl does not report it.
  12. Each ground of rule D11 has an OKLCh chroma of 0.02 or less in both themes.
- **The ast-grep rule `css-color-literal`** rejects a hex color, a call of a CSS color function and a CSS named color in the hand-written CSS of `src/devops_cli/design/css/`, of `docs/assets/css/site/` and of `web/src/`. The rule `css-font-literal` rejects a font name in the same trees: a font is a token variable, such as `var(--font-family-sans)`. The hook `ast-grep-scan` scans the three trees, including the stylesheet of the web UI bundle `web/src/styles.css` (#10919).

## Palette

WCAG 2.x contrast on the built values, computed by coloraide. Each cell gives the hex value, then the ratio on `color.bg` and on `color.surface`.

| Token | Use | Light | Dark | Needs |
| :--- | :--- | :--- | :--- | :--- |
| `color.bg` | Page and chart background | `#ffffff` | `#151514` | - |
| `color.surface` | Code blocks, callouts, the band of SLO tiles | `#f6f6f3` | `#1f1f1d` | - |
| `color.border` | Rules and grid lines only | `#dcdcd6` | `#3b3b37` | No ratio |
| `color.border-strong` | Control borders, chart axes | `#86867f` 3.66 / 3.38 | `#7a7a73` 4.23 / 3.82 | 3:1 |
| `color.fg` | Body text, a single chart series | `#1c1c1a` 17.07 / 15.76 | `#e8e8e3` 14.86 / 13.43 | 4.5:1 |
| `color.fg-muted` | Secondary text, captions, ticks | `#5f5f59` 6.43 / 5.94 | `#a9a9a1` 7.72 / 6.98 | 4.5:1 |
| `color.accent` | Links, focus, a highlighted series | `#0b6e8a` 5.81 / 5.37 | `#78c5da` 9.39 / 8.49 | 4.5:1 |
| `color.status.ok` | State OK | `#007a5e` 5.32 / 4.92 | `#3dc9a0` 8.75 / 7.91 | 4.5:1 |
| `color.status.warn` | State Warn | `#946200` 5.24 / 4.84 | `#f0c04e` 10.75 / 9.71 | 4.5:1 |
| `color.status.error` | State Fail | `#b3261e` 6.54 / 6.04 | `#ff7a66` 7.16 / 6.47 | 4.5:1 |

- `color.status.info`, `color.data.neutral` and `color.syntax.comment` have the value of `color.fg-muted`. Info is neutral, not blue.
- `color.focus` has the value of `color.accent`. Focus is a 2 px outline with a 2 px offset.
- Each status has a tint for its background: `color.status.ok-bg`, `color.status.warn-bg` and `color.status.error-bg`. The status color on its tint has 4.62:1 or more in the light theme and 6.05:1 or more in the dark theme.
- Code on `color.surface`: a comment is `color.syntax.comment` in italics, a string is `color.syntax.string` (the accent), and a keyword is `color.syntax.keyword` (the foreground) in the weight 600. All other code is `color.fg`.
- The lowest ratios: text 4.84:1 (light warn on surface) and 6.47:1 (dark error on surface); other marks 3.38:1 (light border-strong on surface) and 3.82:1 (dark border-strong on surface).
- Light warn and error are 4.0 apart (CIEDE2000) for a reader with deuteranopia. Thus each status shows a shape and a word, and color is never the only sign of a state.

## Chart palettes

Color vision deficiency is simulated with the method of Machado 2009 at severity 1.0 for protanopia, deuteranopia and tritanopia. Distances are CIEDE2000, and OKLab x 100 as the second metric.

### Categorical colors

A categorical color shows the identity of an entity. A chart has at most 3 colored series, in a fixed order, plus "Other". The colors are never cycled, and a color follows its entity across charts.

| Slot | Token | Light | Dark | Use |
| :--- | :--- | :--- | :--- | :--- |
| Series 1 | `color.data.cat.1` | `#a463f2` | `#a463f2` | Every target, Grafana too |
| Series 2 | `color.data.cat.2` | `#e7298a` | `#e7298a` | Every target, Grafana too |
| Series 3 | `color.data.cat.3` | `#002d9c` | `#82cfff` | Targets that follow the theme; not Grafana |
| Other | `color.data.neutral` | `#5f5f59` | `#a9a9a1` | Other, baseline and context |

A single series uses `color.fg`. One highlighted series uses `color.accent`, and its context uses `color.data.neutral`. The status colors are not categorical colors.

The gates of a categorical color:

- chroma 0.10 or more (OKLCh);
- 3:1 or more on `color.bg` and `color.surface` of its theme, and series 1 and 2 also on the four Grafana backgrounds;
- 15 or more (CIEDE2000) from each color of the Google logo;
- 15 or more from each status color, and 8 or more from warn and error under each simulated deficiency;
- 10 or more from "Other" under normal vision and each simulated deficiency.

The gates of the set: each pair 12 or more (CIEDE2000) under normal vision and each simulated deficiency; OKLab 15 or more under normal vision and 8 or more under each simulated deficiency.

The set has 3 colors because no set of 4 colors passes all gates in the light theme with the same hue family in each slot of both themes. Put a 4th entity in "Other", in small multiples or in a table.

### Line patterns

Color is never the only channel. Each line series has its dash pattern, and a reference line has a pattern that no series uses. Points use a circle, a square and a triangle. Bars have direct labels.

| Line | Dash array (px) | Use |
| :--- | :--- | :--- |
| Series 1 | `solid` | The first series, 1.5 px |
| Series 2 | `6 3` | The second series, 1.5 px |
| Series 3 | `8 3 2 3` | The third series, 1.5 px |
| Reference | `2 2` | Thresholds, targets and SLO lines, 1 px |

### Sequential ramp

The sequential ramp shows a magnitude: cividis in 9 steps, `color.data.seq.1` to `color.data.seq.9`. Step 1 is the lowest value. The light theme runs from `#fee838` to `#00224e`, and the dark theme runs from `#00224e` to `#fee838`, so the highest value has the most contrast (15.69:1 and 14.63:1). The lightness (`L*`) is monotonic. Adjacent steps are 7.0 or more apart (CIEDE2000) under each vision.

The faint end has 1.25:1 (light) and 1.16:1 (dark), so a heatmap prints its values or has a data table. Ordered series, such as p50, p95 and p99, use steps 5, 7 and 9 with direct labels. Vega names the ramp `cividis`, and Grafana names it `continuous-cividis`.

### Diverging ramp

The diverging ramp shows a polarity: 9 steps, `color.data.div.1` to `color.data.div.9`. Step 1 is worse (red), step 5 is no change (near the background) and step 9 is better (blue), in both themes.

- Light: ColorBrewer RdBu, reversed. The center has 1.07:1, and the ends have 6.87:1 and 5.90:1.
- Dark: Crameri berlin, reversed. The center has 1.05:1, and the ends have 10.30:1 and 8.80:1.

Use the ramp only where red means worse, such as more latency or more errors. Grafana has no diverging mode: show a change as a line around zero.

### Status in charts

Only an abnormal state gets a status color: the warn and error threshold lines. Status OK is never a series or a line. A page line uses `color.status.error`, a ticket line uses `color.status.warn`, and the line of the 1x budget pace uses `color.fg-muted`.

### Grafana

Grafana does not change a hex color with its theme. Series 1 and 2 use the hex values of `tokens-base.json`, which pass on the four Grafana backgrounds (3.41:1 or more). A third entity uses the Grafana color `text` as the baseline or "Other". In a time series of the mode `fixed`, each query has a color override of its own (`byFrameRefID` or `byName`) with the color, the dash and the width of its slot. A query that draws one line for each value of a label shows the 2 largest entities and "Other": query A is the largest entity, B is the second and C is the rest (#8692). The rank is the size of each entity over the whole time range, such as `topk(2, sum_over_time((<query>)[$__range:$__interval] @ end()))`. The `@ end()` modifier gives the same rank at each step, so an entity keeps its line and its color for the whole range. A bar gauge or a table gives the full breakdown. A time series that draws one line for each value of a label, such as each pod or GPU, can use the Grafana mode `palette-classic` in its place, because shades of one color cannot tell such lines apart (#7996). A Loki query has no `@` modifier, so it uses `palette-classic`. Other charts of more series use the mode `shades` of `text`, or a table. `devops grafana dashboards lint` refuses a time series of the mode `fixed` that draws 2 or more series and has a query with no color override, or a query of one line for each label value with no `topk` of 1 or 2 over a window that `@ end()` pins. A panel that states no color is drawn in the Grafana default palette and gets no such finding. A status uses a Grafana color name that changes with the theme: OK is `text`, Warn is `semi-dark-orange` and Fail is `red`. Heatmaps use `continuous-cividis`. A reader with a color vision deficiency can select the Grafana theme `deut_prot` or `tritanopia`.

## Type

| Face | Use |
| :--- | :--- |
| Source Serif 4 | Reading text of docs pages |
| Source Sans 3 | HTML reports, HTML dashboards, headings, navigation, tables, captions, chart text and buttons |
| Source Code Pro | Code, identifiers, hashes and commands |

Grafana keeps its own fonts, because it has no font setting. The terminal uses the font of the user.

**Delivery.** The design base holds self-hosted OFL-1.1 WOFF2 fonts (latin subset, from Fontsource 5.3.2) under `src/devops_cli/design/fonts/` with `@font-face` rules in `src/devops_cli/design/fonts.css` (`font-display: swap`): Source Serif 4 (400 and 600 normal, 400 italic), Source Sans 3 (400 and 600 normal), and Source Code Pro (400 and 600 normal). The 7 WOFF2 files total 116,360 bytes (113.6 KiB), plus `fonts/OFL.txt` (4,314 bytes). Built Vue docs sites link local `assets/design/fonts.css` and make no request to `fonts.googleapis.com` or `fonts.gstatic.com`. Each font stack has system fonts after the Source face.

| Token | Size | Line height | Weight | Use |
| :--- | ---: | ---: | ---: | :--- |
| `font.size.3xl` | 36 px | 1.2 | 400 | `h1`, the report title |
| `font.size.2xl` | 28 px | 1.2 | 400 | `h2`: the size, not the weight, shows the heading level |
| `font.size.xl` | 22 px | 1.2 | 600 | `h3` |
| `font.size.lg` | 18 px | 1.6 | 400 | Reading text at 40rem and wider (serif on docs pages, sans on HTML reports) |
| `font.size.md` | 16 px | 1.6 | 400 | Reading text under 40rem (serif on docs pages, sans on HTML reports); figure titles in sans at 600 |
| `font.size.sm` | 14 px | 1.4 | 400 | Tables, captions, notes, legends and footnotes (sans) |
| `font.size.xs` | 12 px | 1.4 | 400 | Chart ticks and axis titles only; no text is smaller, but for the texts in a picture (D3) |

Code blocks are 14 px on a 1.5 line, and inline code is 0.875 em. The `h1` of a hero has a display size ([Rules of the layer](#rules-of-the-layer)).

- **Weights.** 400 for text, `h1` and `h2`. 600 for `h3`, table headers, figure titles and the label "Figure N-M.". Tables use no italics for emphasis. Italics are only for code comments and the caption line in Markdown.
- **Numbers.** Each numeric cell, stat and tick uses `tabular-nums lining-nums`. Numbers align right with fixed decimals in each column. Write `,` as the thousands separator, the minus sign U+2212 for a negative value, and a no-break space between a number and its unit ("212 ms", "99.9 %"). Write a multiplier with no space and the sign U+00D7 ("14.4×"). Use IEC prefixes for bytes (KiB, MiB, GiB), ISO 8601 dates and 24-hour UTC times ("14:00 UTC").
- **Case.** Use sentence case for each heading, title, panel title, axis title, legend, form label and table header. Do not use all capitals, but for acronyms, unit symbols and the terminal text of the [phosphor layer](#rules-of-the-layer).
- **Measure.** Reading text is 40rem wide (about 70 characters). Figures and tables are up to 60rem wide.
- **Status marks.** On web pages, a status mark is an inline SVG shape, not a font glyph: web fonts do not have all mark glyphs. [Markup of the parts of a service page](#markup-of-the-parts-of-a-service-page) gives the five shapes.

## Spacing and layout

- **Spacing.** A 4 px base, in rem tokens: `space.1` 4, `space.2` 8, `space.3` 12, `space.4` 16, `space.6` 24, `space.8` 32, `space.12` 48 and `space.16` 64 px. The paragraph gap is `space.4`. An `h2` has `space.16` above it, a 1 px rule and `space.6` padding (the section rule of the SRE books). An `h3` has `space.8` above it. Figures and tables have a `space.8` margin. Table cells have `space.2` above and below and `space.4` on the right.
- **Widths.** The side gutter is `size.gutter` (16 px) at each width, plus the safe-area insets. The reading column is `size.measure` (40rem). Figures and tables are `size.wide` (60rem). The page frame and dashboards are `size.full` (72rem). Margin notes are `size.margin` (15rem).
- **Breakpoints.** `breakpoint.md` (40rem): the body text changes from 16 px to 18 px. `breakpoint.lg` (75rem): the margin notes get their column (40rem text, a `space.12` gap, 15rem notes). An `@media` rule cannot read a custom property, so CSS writes the literals, and a test compares them with the tokens:

```css
@media (min-width: 40rem) { /* breakpoint.md */ }
@media (min-width: 75rem) { /* breakpoint.lg */ }
```

- **Phone (under 40rem).** One column. Margin notes are inline with a 2 px rule on the left. Tables, code and static SVG charts scroll to the side in their own box (`tabindex="0"`, `role="region"` and a label). A static chart keeps `size.chart-min` (40rem), so its 12 px text does not shrink. Captions stay outside the scroll box. Legends go above the chart. SLO tiles wrap to 2 in each row.
- **Wide screen.** Content stops at `size.full`. More width is white space. Text does not stretch.
- **Targets.** Each interactive element is `size.target` (24 px) or larger (WCAG 2.2, success criterion 2.5.8).
- **Surfaces.** `color.bg` for the page and charts. `color.surface` for code blocks, callouts and the band of SLO tiles. `radius.none` for figures, tables, tiles and charts. `radius.sm` (2 px) for buttons, inputs, inline code, and the cards and panels of the [phosphor layer](#rules-of-the-layer). No shadows, but for the glow of that layer in the dark theme. Rules are 1 px. Only the focus outline and the rule under a table header are 2 px.
- **Motion.** `motion.duration.fast` (120 ms) with `motion.easing.standard`, only for hover and a change of theme, and only in `prefers-reduced-motion: no-preference`. The [phosphor layer](#rules-of-the-layer) adds a one-time intro under the same query. Charts do not move.
- **Grafana layout** (24 columns). Row 1: the SLO tiles (SLO target, SLI over the window, error budget left, burn rate now), each `w6 h4`. Row 2: the burn rate (`w12 h8`) and the budget left over the window (`w12 h8`). Then one row of golden signals in the order of the book (latency, traffic, errors, saturation), `w12 h8` each, two in each row. Then collapsed rows for capacity, toil and details.

## Phosphor layer

The phosphor layer is the frame of each page of the project and of its sites (#10917). In the light theme, a page is a paper teletype printout: a screen panel is fan-fold paper with tractor-feed strips and green-bar bands. In the dark theme, a page is a phosphor CRT: a screen panel is glass with scan lines, and headings have a glow. The layer adds 13 tokens to each theme, one token to the base file and one stylesheet, `src/devops_cli/design/css/phosphor.css`. It changes no chart and no dashboard, and a table has the look of the layer only with the class `phosphor-table`.

### Tokens of the layer

| Token | Light | Dark | Use |
| :--- | :--- | :--- | :--- |
| `color.phosphor` | `#1d6a3a` | `#7ed99b` | Prompts, hot keys and tags (text) |
| `color.amber` | `#875300` | `#eeb057` | Modem lines and LEDs (text) |
| `color.screen` | `#ffffff` | `#0f1310` | Background of a screen panel: paper or glass |
| `color.band` | `#e8f1e8` | `#090b0a` | Green-bar band or scan line (decoration) |
| `color.strip` | `#ffffff` | `rgba(15, 19, 16, 0)` | Fill of a tractor-feed strip (decoration) |
| `color.hole` | `#dcdcd6` | `rgba(59, 59, 55, 0)` | Feed holes and perforation line (decoration) |
| `color.glow.text` | `rgba(29, 106, 58, 0)` | `rgba(126, 217, 155, 0.35)` | Glow of headings, hot keys and prompts |
| `color.glow.art` | `rgba(29, 106, 58, 0)` | `rgba(126, 217, 155, 0.45)` | Glow of line art |
| `color.glow.screen` | `rgba(29, 106, 58, 0)` | `rgba(126, 217, 155, 0.07)` | Bloom in a screen panel |
| `size.feed` | `1.5rem` | `1.5rem` | Width of a tractor-feed strip (base file) |
| `size.band` | `2.4rem` | `1px` | Largest height of a band. Height of a scan line |
| `size.band-period` | `4.8rem` | `3px` | Largest height of a band and its gap. Height of a scan line and its gap |
| `glow.blur.text` | `0rem` | `0.5rem` | Blur radius of the text glow |
| `glow.blur.art` | `0px` | `2px` | Blur radius of the line-art glow |

- `color.phosphor` and `color.amber` are text colors. Each one has a contrast rule of 4.5:1 on `color.bg`, `color.surface` and `color.screen`. The lowest ratios are 5.94:1 (light amber on surface) and 8.63:1 (dark amber on surface). On `color.band`, the two colors have 5.56:1 or more.
- `color.screen` and `color.band` are backgrounds and have no contrast rule. `color.strip` and `color.hole` are decoration and have no contrast rule.
- `size.feed` has one value, in the base file. A screen panel has the feed width in its side padding in both themes, so text has the same place on paper and on glass.
- In the dark theme, the alpha of `color.strip` and of `color.hole` is zero. Thus glass shows no feed strip, no hole and no perforation line, and its scan lines go across the full width.
- `size.band` and `size.band-period` have a value for each theme. Paper has wide green-bar bands, and glass has thin scan lines. A green-bar band has the height of one line of the text of its panel, and the first band is behind the first line, so no band cuts a line.
- A glow color is the phosphor color of its theme with an `alpha` in the token. The build writes it as `rgba()` in the token CSS, so hand-written CSS calls no color function. In the light theme, each alpha and each blur is zero.

### Rules of the layer

- **Glow.** Only the dark theme has a glow, and only headings, hot keys, prompts and line art have it. A text glow is `text-shadow` with `var(--glow-blur-text)` and `var(--color-glow-text)`. A line-art glow is a `drop-shadow` filter with `var(--glow-blur-art)` and `var(--color-glow-art)`. A screen panel has a bloom in `color.glow.screen`. The light theme uses the same declarations, and they draw nothing. No element has a shadow of another kind.
- **Intro.** A page can show a one-time intro. The cursor of the brand blinks three times, the command of the hero types in, its output line shows, and the strokes of the line art draw. A part that shows in one step jumps at the start of its step (`step-start`): Chromium can end an animation a fraction before 1, and a jump at the end then does not occur. Each time is a multiple of `motion.duration.fast`, and the intro ends in less than 3 s. The intro is CSS only, with no script, and each of its rules is inside `prefers-reduced-motion: no-preference`. No animation repeats without end. A reader who asks for reduced motion sees the final state at once.
- **Terminal text.** Terminal text, such as `CONNECT 14400/ARQ/V42BIS`, a shell prompt, the brackets of a hot key or `NAME(7)`, is decoration. Its element has `aria-hidden="true"`, and it holds no information that the page does not give in other text. It can use capitals.
- **Display heading.** The `h1` of a hero has `font.size.3xl`, and from 75rem it has the display size `calc(var(--font-size-3xl) * 1.6)` (57.6 px). A page has one hero at most. The `h1` of the 404 page has the display size from 40rem. Each other `h1` keeps `font.size.3xl`. The `h1` of a hero is 18 characters wide at most. A zero of Source Sans 3 is 0.497 of the font size wide, so the largest width is 9 times the font size: `calc(var(--font-size-3xl) * 9)`, and from 75rem `calc(var(--font-size-3xl) * 1.6 * 9)`. A dimension token of the DTCG format has the unit `px` or `rem` only, so `18ch` cannot be a token.
- **Radius.** A card, a link card, a screen panel and the box of a fact use `radius.sm`.
- **Sizes.** The stylesheet holds no length and no time as a literal: each one is a token variable or a `calc()` of token variables. For example, the 88 px of an 88x31 button is `space.16` and `space.6`. The 28 px of a card icon, of the logo mark and of the mark of an 88x31 button is `space.6` and `space.1`, and the 68 px of the text of an 88x31 button is `space.16` and `space.1`. The height of a green-bar band is one line of the text (`1lh`), up to `size.band`. Only the widths of the `@media` rules are literals.
- **Selected state.** A menu item reads its selected state from the ARIA attribute, and no class repeats it: `aria-pressed="true"` on a button that is on, and `aria-current` on the link of the open page. The value `false` of each attribute is not selected.
- **Sign of a state.** Color is never the only sign. A status has a shape and a word. A selected item has inverse video and the ARIA attribute. The value of a meter is in the text above it.
- **Forced colors.** A high contrast mode of the system (`forced-colors: active`) removes each background. The selected menu item then has the system colors `Highlight` and `HighlightText`, and its focus outline has `CanvasText`. A meter has `CanvasText` for its value and for a line around its track. No other rule of the stylesheet names a color.
- **Classes.** Each class starts with `phosphor-`. A part of a component is `phosphor-<component>__<part>`, and a variant is `phosphor-<component>--<variant>`. The stylesheet sets no style on a bare element, so it does not change a page that uses no class of the layer.

### Components

| Component | Class | Use |
| :--- | :--- | :--- |
| Menu bar with hot keys | `phosphor-menu` | The primary navigation, sticky from 40rem. Parts: `__brand`, `__cursor`, `__list`, `__item`, `__bracket` and `__key`. In the brand, `__logo` is the slot of a logo mark of 28 px, and `__accent` gives the accent color to a part of the name. Put the name in one element (`<span>example<span class="phosphor-menu__accent">.com</span></span>`), because the brand puts a gap between its direct parts. The variant `__item--cta` marks the main action. An item is a link or a button, and a button shows no browser style. An item shows inverse video on hover and when it is selected ([Rules of the layer](#rules-of-the-layer)). |
| Section rule with a kicker | `phosphor-rule` | The header of a section: a 1 px rule, the `h2` below it and a line of terminal text on the rule. Parts: `__kicker`, with `__prompt` for the prompt sign. The variant `--center` centers the heading and the kicker. |
| Man-page header | `phosphor-man` | Terminal text on a section rule in place of the kicker: a name at each end (`__name`) and a title in the middle (`__title`, shown from 40rem). |
| Screen panel | `phosphor-screen` | A panel of paper or glass for line art, steps or the text of a 404 page. It draws the feed strips, the bands or scan lines and the bloom from the tokens. |
| Card | `phosphor-card` | One item of a grid: an `h3`, text, a number on the top border (`__id`) and a line of tags (`__tags`). A card of a service has a status mark on the top border (`__status`) in place of the number. The status is a short text, such as "Fail (0/1)": a long cause goes into the body of the card. A `dl` of metrics (`__metrics`) takes the place of the tags. It has one `div` for each pair of `dt` (the name) and `dd` (the value). The value is `-` when there is no value, and its color shows no state. A head (`__head`) puts an icon of 28 px in the accent color (`__icon`) at the side of the `h3`. |
| Link card | `phosphor-link-card` | A card that is one link: an `a` element with `phosphor-card` also. Parts: a line of a directory list (`__path`, with `__mode`). |
| Steps | `phosphor-steps` | An `ol` of an order of work. Each item gets a counter such as `[01]`. The variant `--total` shows the number of steps also, such as `[01/03]`: the page sets `--phosphor-steps-total` on the list to a string, such as `"03"`. |
| Facts | `phosphor-facts` | A `dl` of short values, with one `div` for each pair of `dt` and `dd`. |
| Status mark | `phosphor-status` | The state of a thing: an inline SVG shape and one `span` with the word (T6). Variants: `--ok`, `--warn`, `--fail`, `--info` and `--unknown`. More text can follow the word, such as "Warn (1/2)". A page error is a status mark also: a `p` with `--fail` and `role="alert"`, whose text starts with "Fail:". |
| Meter | `phosphor-meter` | A `<meter>` for a measured value between limits, such as the used memory. The browser takes the length and the color from the attributes, so the page sets no style and no class for the state. |
| Table | `phosphor-table` | A `table` of measured values that follows the [table rules](#table-rules). Parts: the scroll box around the table (`__box`, T7), a number and the header of its column (`__number`, T4), and an identifier in the mono face (`__name`). |
| Field | `phosphor-field` | A text input or a search input (`input`). It has the width of its container. The page gives its name with a `label` or with `aria-label`: a placeholder is not a name. |
| Button | `phosphor-button` | A link that starts an action. Variants: `--ghost` and `--large`. Part: `__prompt`. |
| 88x31 button | `phosphor-button-88x31` | A badge of the early web with live text, 88 px by 31 px. Parts: a mark of 28 px (`__mark`) and a text of 68 px at most, on one line or on two (`__text`). A word that is longer than a line breaks, and the button cuts a third line: keep the text to two lines of 8 characters. |
| 404 page | `phosphor-not-found` | The frame of the 404 page. It holds a screen panel with the `h1` and a button to the home page. The panel has `space.12` above and below its text. |

The hero frame `phosphor-hero` is not a component. It holds the display heading and the parts of the intro. The terminal lines are `__tty`, with `__modem`, `__prompt`, `__typed`, `__cursor` and `__output`. The line art is `__art`, with `__draw` on each stroke that has `pathLength="1"`. A page sets `--phosphor-step` on a stroke to give its place in the intro. A stroke of the line art has the phosphor color. Its parts give the other colors: `__grid` (the border color, 1 px), `__muted` and `__accent`. A shape with a fill and no stroke is `__face` (the screen color), `__dot` (the phosphor color) or `__led` (the amber color). The drawing is the work of the site.

### Markup of the parts of a service page

A page draws the shape of a status, because a stylesheet cannot give an inline SVG. The five shapes are the shapes of the reports:

```html
<span class="phosphor-status phosphor-status--ok"><svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="7" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M5 8.5 7 10.5 11 6" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg><span>OK</span></span>
<span class="phosphor-status phosphor-status--warn"><svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><polygon points="8,1.5 15,14 1,14" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/><line x1="8" y1="6" x2="8" y2="10" stroke="currentColor" stroke-width="1.5"/><circle cx="8" cy="12" r="0.8" fill="currentColor"/></svg><span>Warn</span></span>
<span class="phosphor-status phosphor-status--fail"><svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><polygon points="5,1.5 11,1.5 14.5,5 14.5,11 11,14.5 5,14.5 1.5,11 1.5,5" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/><path d="M6 6 10 10M10 6 6 10" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg><span>Fail</span></span>
<span class="phosphor-status phosphor-status--info"><svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><rect x="2" y="2" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.5"/><line x1="8" y1="7" x2="8" y2="11.5" stroke="currentColor" stroke-width="1.5"/><circle cx="8" cy="4.8" r="0.8" fill="currentColor"/></svg><span>Info</span></span>
<span class="phosphor-status phosphor-status--unknown"><svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="7" fill="none" stroke="currentColor" stroke-width="1.5" stroke-dasharray="2.6 1.8"/></svg><span>Not known</span></span>
```

The status and the metrics of a service are in its card, and the state of a button is in its ARIA attribute:

```html
<a class="phosphor-card phosphor-link-card" href="https://example.com/">
  <p class="phosphor-card__status"><!-- a status mark --></p>
  <h3>Service</h3>
  <dl class="phosphor-card__metrics"><div><dt>Requests</dt><dd>0.03/s</dd></div></dl>
</a>
<button type="button" class="phosphor-menu__item" aria-pressed="true">Dark</button>
<input class="phosphor-field" type="search" placeholder="Filter services" aria-label="Filter services">
```

A meter comes after the text that gives its value. A value in a higher region has a status mark in that text:

```html
<p>Memory: 74.8 % of 156.9 GiB <!-- the status mark "Warn" -->
<meter class="phosphor-meter" min="0" low="70" high="85" max="100" optimum="0" value="74.8" aria-label="Memory, percent"></meter></p>
```

- `low` and `high` are the two limits, and `optimum` is the best value. With `optimum="0"`, a value under `low` has `color.status.ok`, a value between the limits has `color.status.warn`, and a value above `high` has `color.status.error`. With `optimum="100"`, the order is the opposite, such as for an error budget. Browsers do not agree on a value that is equal to a limit.
- `aria-label` or `aria-labelledby` gives the name. With no value, the page shows `-` and no meter.

A table is in its scroll box. The box has a name, and the keyboard can scroll it (T7):

```html
<div class="phosphor-table__box" tabindex="0" role="region" aria-labelledby="nodes">
  <table class="phosphor-table">
    <thead><tr><th scope="col">Node</th><th scope="col" class="phosphor-table__number">CPU (%)</th></tr></thead>
    <tbody><tr><th scope="row" class="phosphor-table__name">worker-1</th><td class="phosphor-table__number">12.4</td></tr></tbody>
  </table>
</div>
```

### Use the CSS in another repository

`devops design export` writes the built CSS and self-hosted font set from the package data to a directory: `tokens-base.css`, `tokens-light.css`, `tokens-dark.css`, `tokens-dark-explicit.css`, `phosphor.css`, `fonts.css`, and `fonts/` (7 WOFF2 files totaling 116,360 bytes plus `OFL.txt`). A page loads `fonts.css` and the five CSS files in that order with no external font origin. No repository copies a variable or downloads a font by hand. The option `--check` writes no file. It exits with code 1 and names each file that is absent or differs from the package data. Thus a check of the other repository finds an old copy.

```bash
devops design export --out assets/css
devops design export --check --out assets/css
```

In Python, `devops_cli.design.phosphor_css()` gives the five files as one text.

The option `--service` selects the stylesheet of one [hosted service](#hosted-service-uis): `argocd` or `gitea`. The command then writes `<service>.css` to the directory and no other file. With `--check`, it compares the bytes of that file only. So the stylesheet can be in a directory with other files.

```bash
devops design export --service argocd --out <dir>
devops design export --service argocd --check --out <dir>
```

## Chart rules

| Rule | Name | Rule text |
| :--- | :--- | :--- |
| C1 | Form | One message in each chart. A line for change over time, a bar or a dot for a comparison, a stat for one number and a table for exact values. No pie with more than 3 parts, no 3D and no two y-axes. |
| C2 | Title and subtitle | The figure title states the finding in sentence case ("The 6 h burn rate crossed its 6x page line once in 48 hours"). The subtitle gives the SLO or the measure, the window and the step, n, the source, and "illustrative data" when the data is an example. An own estimate follows F4. A dashboard panel title names the signal and the measure ("Latency: p95 of successful requests"). |
| C3 | Captions | "Figure \<section\>-\<n\>." is below the figure. "Table \<section\>-\<n\>." is above the table, outside its scroll box. A caption tells how to read the chart and where the data comes from. GitHub removes `figure` and `figcaption`, so in GitHub Markdown the figure caption is an italic line below the image, and the table caption is a bold line above the table. |
| C4 | Axes and units | Each value axis has a title with its unit in parentheses ("Burn rate (x)", "Latency, p95 (s)"). Every panel uses one unit id for each quantity from the C4 unit table below (`CONST_GRAFANA_UNIT_IDS`). 3 to 5 ticks on round numbers. Ticks are 12 px in `color.fg-muted`. The axis line is `color.border-strong`. |
| C5 | Zero baseline | Bars, columns, areas, rates, ratios and burn rates start at 0. Only a line that shows a level can start at another value, with a labeled axis and a note in the subtitle. A log axis says "log scale". |
| C6 | Ink | Only horizontal grid lines, 1 px in `color.border`. No frame, plot background, gradient, shadow, texture or decoration. Lines are 1.5 px (`chart.stroke.data`). The highlighted series is 2.5 px in `color.accent`. A 2 px gap in `color.bg` is between stacked segments and between bars. |
| C7 | Color | At most 3 colored series (`chart.max-series`), in the order `cat.1` to `cat.3`, plus "Other" in `color.data.neutral`. Color follows the entity. Status colors show only a state. Text never has a series color. Each series has its dash pattern, a direct label at a peak or at the end of the line, and a legend when the chart has 2 or more series. |
| C8 | References | Thresholds, targets and SLO lines are 1 px lines with the dash `2 2` and a direct label at the left end in the plot, so the label stays visible when the chart scrolls on a phone. Labels have a 3 px halo in `color.bg`. Deploys and incidents are vertical 1 px dotted lines in `color.fg-muted` with a label above the plot. |
| C9 | Sample size | Each aggregate states n and the window. Do not show p99 when n is less than 100, or p95 when n is less than 20: print "low sample" and the n. The caption marks each window with n less than 30. |
| C10 | Uncertainty | Show only measured intervals, as a band at `chart.band-opacity` (0.2) or as error bars, and name the method ("95 % CI, bootstrap, 1,000 resamples"). A range from minimum to maximum is not an interval. An own estimate follows F4. A benchmark shows the spread next to the median. |
| C11 | Accessibility | An SVG chart has `role="img"` with a `title` and a `desc` that states the message. A data table follows in a `details` element. No information is only in a hover. |
| C12 | SRE patterns | For an SLO over a window of 28 or 30 days (SRE workbook, Table 5-8, and the window catalogs of Sloth): (a) the SLO panel has four tiles: the SLO target with its window, the SLI over the window, the error budget left in %, and the burn rate now. Each tile shows a 36 px number and a state shape with a word. Budget thresholds: more than 25 % neutral, 0 to 25 % warn, less than 0 % error. (b) The error budget chart shows the budget left (%) over the window, from 100 %, with a dashed line of even burn to 0 % at the end of the window. (c) The burn-rate chart shows the 1 h series against its page line of 2 % of the budget, the 6 h series against its page line of 5 % of the budget, and the 1x line of the budget pace (a ticket on the 3-day window, 10 %). The page lines follow the SLO window: 13.44x and 5.6x for 28 days, 14.4x and 6x for 30 days. y starts at 0, and the unit is x. Never draw a 1 h series against the 6x line. (d) The golden signals, in the order of the book: latency of successful requests (s; p50, p95 and p99 as sequential steps 5, 7 and 9), traffic (reqps), errors (percentunit, with the SLO line) and saturation (percentunit, with the limit line). (e) Toil: stacked columns of hours each week from zero, 3 categories plus "Other", with labeled totals. (f) Capacity: the lines of use, request and limit, and the headroom as text. Label a projection as a projection. |
| C13 | Terminal charts | A sparkline or a waterfall in the terminal prints the minimum, the maximum and the unit next to its block characters. Color never holds the meaning. |
| C14 | Grafana mapping | Series 2 uses the Grafana dash preset `[10, 10]`, and series 3 uses the dash `[30, 3, 3]`. A reference line is a constant query, such as `vector(14.4)`, with a display name, a role color name and the line style `dots` (`[0, 10]`, 1 px). `fillOpacity` is 0 on a time series that draws lines; the fill of a bar, a state timeline or a status history is its data. The legend is a list for 3 series or fewer, else a table with last, mean and max. |
| C15 | Sections | One unit in each panel: counts and durations do not share a panel. Each section of a dashboard or a report starts with its error ratio over the window, in `percentunit`. Its golden signals come next, before a breakdown, a table or a detail panel. A breakdown of more than 3 entities is a sorted table or a bar gauge with drill-down links, not a line chart. On a service dashboard, the SLO row gives the error ratio of the service, so the order is the SLO row, the burn rate and budget row, then the golden signals ([Spacing and layout](#spacing-and-layout)). |

### C4 unit table

One Grafana unit id for each quantity (`CONST_GRAFANA_UNIT_IDS` in `src/devops_cli/config/constants.py`, #8879):

| Quantity | Unit id |
| :--- | :--- |
| Duration | `s` |
| Ratio from 0 to 1 | `percentunit` |
| Size | `bytes` (IEC) |
| Byte rate | `binBps` |
| Link rate | `bps` |
| Request rate | `reqps` |
| Operation rate | `ops` |
| Count | `short` |
| Identifier | `none` |
| Count in each hour | `/h` |
| Money | `currencyUSD` |
| Burn rate | `x` |
| Time stamp | `dateTimeAsIso` |
| Temperature | `celsius` |
| Power | `watt` |
| Token rate | `suffix: tok/s` |

## Table rules

| Rule | Name | Rule text |
| :--- | :--- | :--- |
| T1 | Caption | "Table \<section\>-\<n\>." is above the table, outside its scroll box, in 14 px sans. The caption tells what the table shows, the window in UTC, n and the source. In Markdown, a bold line "Table N." is above the table. |
| T2 | Rules | A 2 px rule in `color.fg` under the header row, and a 1 px rule in `color.border` under each body row. No vertical rules, zebra fill, cell backgrounds or shadows. The radius is 0. |
| T3 | Text | 14 px Source Sans 3 on a 1.4 line. The header is 600 in sentence case. Text aligns left. A cell does not wrap a number. |
| T4 | Numbers | Numbers align right with `tabular-nums lining-nums` and fixed decimals in each column. Write `,` as the thousands separator, the minus sign U+2212. The unit is in the column header, not in the cells ("Latency, p95 (ms)"). A column of changes has a sign ("+2.4", "−8.1"). |
| T5 | Empty and special values | A hyphen-minus `-` for a number or a text with no value in HTML and Markdown. A state with no reading is "Not known" (T6, F2). "low sample" with the n when C9 applies. No emoji as data: write "Yes" or "Pass". |
| T6 | State column | In HTML, a state is an inline SVG shape with a word. "OK" is a circle with a check, "Warn" is a triangle with "!", and "Fail" is a hexagon with "x". "Info" is a square with "i", and "Not known" is a dashed circle (F2). In Markdown and the terminal, a state is a text mark with the word, and the mark of "Not known" is `?`. "Not run" is a result (T9) and has no shape. |
| T7 | Width | A table is in a box with `overflow-x: auto` (`tabindex="0"`, `role="region"`, `aria-labelledby` the caption), up to 60rem wide. The page never scrolls to the side. |
| T8 | Markdown alignment | `\| :--- \|` for a text column and `\| ---: \|` for a number column, with spaces, in hand-written and generated files. |
| T9 | Check results | One table format for check results, with the columns Check, Result and Link. |
| T10 | Postmortem | Action items have the columns Item, Type, Owner role, Issue and State. A timeline has the columns Time (UTC) and Event. |

## Drawing rules

A drawing shows the parts of a thing, a flow or a place. The rules come from dan-petty/technoscaper, a 3D world of technology, and they hold for a Mermaid diagram, a picture and hand-made line art. A chart follows the [chart rules](#chart-rules).

| Rule | Name | Rule text |
| :--- | :--- | :--- |
| D1 | Use | Use a drawing where a reader needs an overview, as the table [Where a drawing is used](#where-a-drawing-is-used) tells. When a sentence, a list or a table alone gives the overview as fast, use that and no drawing. A drawing does not take the place of a chart: C1 forbids 3D for measured values. The one exception is a drawing of sizes to scale (D13). |
| D2 | Source | The source of a picture is Mermaid `flowchart` text in git, with no `init`, `classDef`, color or HTML. The one permitted `style` line is the dashed outline of D8. Nobody edits a picture by hand. A file `<name>.sha256` beside the text of a picture pair holds its hash. |
| D3 | Picture pair | Technoscaper draws the text two times: in the style Axonometric for the light theme and in the style Phosphor for the dark theme. A picture is 1200 x 630 px, and the names of its boxes have 12 px or more down to a width of 800 px. The names of the groups and the texts on the lines are smaller at each width. The text of D12 gives all of them. Inside a picture, the font, the paper color and the shadows of its style stay. |
| D4 | Size | A flowchart has 15 boxes or fewer, in 6 groups or fewer. The name of a box has 28 characters or fewer, the name of a group has 34 or fewer, and the text on a line has 24 or fewer. Split a larger flowchart, or write a table. The hooks `pygrep-mermaid-box-name`, `pygrep-mermaid-box-count` and `pygrep-mermaid-group-count` read the limits of the box names, the boxes and the groups in the root documents and in `docs/`. A picture has 6 boxes or more: a project with fewer parts has no picture and uses Mermaid text or a list. |
| D5 | Shape | The ratio of width to height of the whole drawing is between 1:2.5 and 2.5:1. A long chain turns a corner. The main flow has one direction. The parts beside it stand in groups, and a separate flow enters from its own side. A chain with no branch is a numbered list and not a diagram. |
| D6 | Labels | No two texts overlap. The name of a part stands on clear ground, at the foot of the part when there is a place. A line to a label is the second choice. The target for lines that cross, or that go through a text, is zero. Leave out a label that has no place, or show a number and a numbered list. |
| D7 | One lit part | In a picture, only the lit part of an icon and the lines that carry something have the strong color. In hand-made line art, one part has `color.accent`. When a page lets the reader select a part, only that part has the strong color. The icon of a card has one color ([Components](#components)). |
| D8 | Dashes | A dashed outline marks a thing that is not certain: unknown, estimated, planned or ended. The name or the caption tells which one, such as "Cache (planned)". In Mermaid text, the line `style <id> stroke-dasharray: 4 4` makes the outline. A dash in a chart marks a series or a reference (C7, C8), so this rule does not apply to charts. |
| D9 | Lines | A line starts on one thing and ends on another, with no gap. Read it as a sentence: the start, the text and the end. `-->` is the main flow: a call, an order or data. `-.->` is what happens beside it: a copy, a backup, a log, a watch or a step after a failure (`metrics -.->\|scrapes\| api`). Do not use `==>`: the pictures draw it thinner than `-->`. When a drawing has the two forms, the caption explains them. |
| D10 | Icons | An icon is a small model of the real device, or a sign that the industry knows. It has few large parts, one lit part and no logo of a vendor. Each icon has the same isometric pose: parallel lines stay parallel, the parts stand along three axes, and no part faces the reader. A crate is not the icon of a technology. A reader who does not see the names can tell what an icon is: if not, change the icon. |
| D11 | Ground | The ground of a page and of a drawing is quiet: `color.bg`, `color.surface`, `color.screen` and `color.band` have an OKLCh chroma of 0.02 or less. The strong color belongs to the drawing. A status tint and inverse video mark a state and are not a ground. |
| D12 | Text beside it | The alt text states the message. The same facts are in text on the page: the Mermaid text, a list of the parts or 3 to 7 numbered steps. No fact is only in a picture. |
| D13 | Scale | A drawing that compares sizes says "to scale" and has a ruler. A drawing whose sizes can mislead says "not to scale". |

### Make a picture

Technoscaper (MIT) is the drawing tool, and devops-cli has no renderer of its own ([ADR 0083](adr/0083-technoscaper-draws-the-pictures-of-the-projects.md)). The steps need Linux, Node.js 22.7 or later with npm, and Podman. The first run downloads a browser image that uses 3 GiB of the disk.

1. Write the text to `<name>.mmd`, and keep the limits of D4. Put a name with parentheses in quotes: `cache["Cache (planned)"]`.
2. In a clone of dan-petty/technoscaper, run `tools/pair.sh <folder>/<name>.mmd`. It writes `<name>-light.png` in the style Axonometric, `<name>-dark.png` in the style Phosphor and `<name>.sha256` beside the text. It writes nothing when it cannot read the text.
3. Look at the two pictures. Correct the text until D5, D6 and D10 hold.
4. The commit hooks of devops-cli refuse a file of more than 500 KiB. In a checkout of devops-cli, reduce a larger picture to 256 colors:

   ```bash
   uv run python -c 'import sys; from PIL import Image; Image.open(sys.argv[1]).convert("RGB").quantize(256).save(sys.argv[1], optimize=True)' <folder>/<name>-dark.png
   ```

5. Commit the text, the hash and the two pictures. In the folder of the text, `sha256sum --check <name>.sha256` fails when the text changed after the pictures.

The last known word of a name selects the icon: "Ansible for nodes" gets a server, and "Helm packages" gets a parcel. [`choose.js`](https://github.com/dan-petty/technoscaper/blob/main/src/graph/choose.js) holds the words. When a name has no known word, the shape of the box and then its id select the icon: `ingress[Traefik]` gets a gateway. Keep the name that the repository uses, and change the id.

```html
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/parts-dark.png">
  <img src="docs/assets/parts-light.png" width="1200" height="630" alt="A request goes through the gateway to the service and its database">
</picture>

_Figure 1-1. The parts of the service. A line goes from the caller to the part that it calls._
```

GitHub and the docs sites show this block. The Vue renderer reads it only in this form: the four lines as a block of their own, so not directly after a line of a paragraph, with an empty line or the end of the page after them, no other attribute, and two relative paths of PNG, WebP, AVIF or JPEG files in `docs/`. It shows each other raw HTML tag as text, and the strict build fails on it. A page of a docs site shows the picture of its theme, and the theme switch changes the picture (P6). A browser loads the other picture only when the page shows it. The Zensical build shows the picture of the system theme, and its palette toggle does not change the picture.

### Where a drawing is used

| Surface | Drawing | Reason |
| :--- | :--- | :--- |
| Head of a README, which is also the home page of the docs site | One picture pair of the parts of the project | The reader decides in seconds if the project is useful |
| Preview card of a site | The light picture of the first pair of the home page. The Vue renderer names it when `extra.og_image` of `zensical.toml` is absent. The title and the description of the card hold the text | A card has one job, and equal cards tell nothing apart |
| Preview card of a repository | The light picture of the pair, if there is one. A person uploads it in the settings of the repository on GitHub | As the preview card of a site |
| Architecture page, other diagram of a document | Mermaid text. An overview can have a picture pair also, and then the block and `<name>.mmd` hold the same text | The text stays readable, and the picture gives the orientation |
| Hero of a home page | Line art of the site in the [hero frame](#components) | One small drawing gives the page its subject |
| 404 page | Line art of an empty base with a dashed outline (D8) in the screen panel | The page is not there |
| Report or postmortem in Markdown | Mermaid text only | The finding is the message |
| Report in HTML | None | No code of the reports draws Mermaid text |
| Grafana dashboard, chart, table, log | None | Depth makes a value harder to read |
| Terminal output, resume, changelog, hosted service UI | None | The surface has no place for a picture, or its reader does not want one |

Technoscaper is the source of these rules and no target of the page frame. The floors of this spec apply to it: text of 12 px or more, the contrast ratios, the focus outline and a word for each state.

## Fact rules

The rules hold for each text, table, chart, report and page that states a fact.

| Rule | Name | Rule text |
| :--- | :--- | :--- |
| F1 | Source | A fact that a reader can doubt has its source directly after it: a link with the name of the publisher. For a chart or a table, the subtitle or the caption gives the source (C2, C3, T1). A list of sources gives the date of reading (`YYYY-MM-DD`). If no source gives a number, leave the number out, but for an own estimate (F4) or an own measurement (F5). |
| F2 | Not known | A state with no reading is "Not known" (T6). It is never "OK", and a summary counts it apart: "7 of 9 are OK, 2 are not known". A number with no reading is `-` (T5), and it is never zero. A check that did not run is "Not run" and not "Pass". A code of a scale has its meaning in words: "R0 (none)". |
| F3 | Time of a reading | A live value and a stored value show the time of the reading in UTC. A page tells if the value is live or stored. A page that cannot read again shows the last value with its time. |
| F4 | Own estimate | An own estimate starts with "About" and says "our estimate". It gives the range, the calculation and the sources. It uses only facts of the thing itself, never the values of similar things. In a drawing it has a dashed outline (D8), and in a chart its name holds the word "estimate". In a table, the cell holds only the number, and the name of the row holds the word "estimate" and the range. |
| F5 | Claim | A statement of a party about itself is a claim until another source confirms it. A comparison marks each one as "Confirmed", "Differs" or "Claim". An own measurement is "Measured". |
| F6 | Limits | A data set, a benchmark and a report tell what they leave out and what they cannot show. The limit stands beside the result, not only in another document. |
| F7 | Counts | Write a count in a text only when a command makes it or a check compares it. If not, leave it out. |
| F8 | Credits | A picture, a font or a data set of another party has its credit, its license and its address in the repository that shows it. |

## Page rules

The rules hold for each web page of the project.

| Rule | Name | Rule text |
| :--- | :--- | :--- |
| P1 | Addresses | A thing that a reader can select has an address that opens it again. A new name does not change the address. When a page moves, the old address leads to the new one. A name of a thing that has its own page is a link to that page. |
| P2 | Keys | Tell a reader to press a key only when the page handles that key. Brackets around a letter, such as `[G]itHub`, are decoration and have `aria-hidden="true"`. |
| P3 | Motion and data | `prefers-reduced-motion` stops the motion and never the data. |
| P4 | Input of the reader | Text that a reader enters stays in the browser. In an address it stands only after `#`. A request that sends it needs a button that says so. |
| P5 | Failure | A failed load leaves the last complete content on the page. One sentence tells what did not work, and one sentence tells the next step. |
| P6 | Choice of the reader | A choice of the reader, such as the theme, wins over an automatic value and stays on the next page. |
| P7 | Report a mistake | A public page has a link that opens an issue with the address of the page. The link holds no text that the reader entered. |

## Rules for each target

Each item applies the spec to its target. The rules of a target are in force when its item merges. A new artifact follows the spec from its first pull request.

| Target | Rules | Item |
| :--- | :--- | :--- |
| Docs site | The site that `uv run devops docs site build` builds with the Zensical renderer: a local build and the job Docs Site Build. The published site of devops-cli is a site of the Vue renderer (row "Sites of the Vue renderer"). The frame of each page is the [phosphor layer](#phosphor-layer). `zensical.toml` loads the three token files, `phosphor.css` and then `docs/assets/css/site/theme.css` (`extra_css`). The repository holds no copy of `phosphor.css` under `docs/`: the stage of `devops docs site build` writes the stylesheet of the design package beside the token files of the staged pages. `theme.css` maps the theme variables of Zensical to the token variables, under the selectors `[data-md-color-scheme="default"]` and `[data-md-color-scheme="slate"]`. The dark values come from `tokens-dark-docs.css`. The system theme sets the first scheme, and the palette toggle lets the reader select another. The templates of `overrides/` hold the parts with a class of `phosphor.css`. The menu bar is the header and the tabs of the theme in the mono face on `color.bg` with a hairline rule: the brand (`phosphor-menu__brand`) is the name of the site with the block cursor, a tab shows in inverse video on hover, and the open tab and the open page of the navigation have `color.phosphor`. Each page starts with the section rule with a kicker (`phosphor-rule`): `$ cat` and the path of the source file. Each `h2` has a 1 px rule above it. Each code block is a screen panel (`phosphor-screen`, the setting `pymdownx.highlight.css_class`), with the copy button in the top right corner of its text area. A page has no index cards: the Vue renderer shows the HTML of a card as text, and the two renderers read the same Markdown. The 404 page frame is `phosphor-not-found` with a screen panel and a button to the home page. The footer shows the build data in the mono face and the 88x31 button to the repository. One css2 request of the theme CSS loads the three Source faces with `display=swap`, and `theme.font` is `false`, so no face loads twice. The reading text is Source Serif 4 at 16 px, and 18 px from 40rem. The theme sets the root font size to 125 %, and `theme.css` keeps it at 125 % in a window from 1600 px, where the theme makes it larger. `theme.css` divides each token with a length in rem by 1.25 for the elements of the page, and a test fails when a token has no such line. The `:focus-visible` outline is 2 px in `color.focus` with a 2 px offset. The code roles are the syntax tokens: comments in italics, strings, keywords at weight 600 and all other code in `color.fg`. The breakpoints are 40rem and 75rem. The caption classes are `doc-caption` and `doc-caption--table`. One SVG favicon. The header, the tabs and the navigation keep the markup of the theme, so they do not have the class `phosphor-menu`, and a tab has no hot key. The job Docs Site Build runs a layout check in Google Chrome: 4 pages at 400 px and 1280 px in both schemes, with no sideways scroll, every text pair at 4.5:1 or more and each part of the frame. | #4745 (done), #10918 (done) |
| Sites of the Vue renderer | `devops docs site build --renderer vue` builds the site of each repository that uses the shared Pages workflow. Each page has the frame of the [phosphor layer](#phosphor-layer): the menu bar with the name of the repository, the search field, the theme switch and the link `[G]itHub`; the section rule with the kicker `$ cat <file>`; a screen panel for each code block; and the 88x31 button in the footer, after the build data. The navigation is a column at the left from `breakpoint.md`, and it comes after the text under that width. From that width the menu bar stays at the top, and a jump to a heading stops under it. A site with one page has no search field. It has no navigation too, unless the navigation holds an external link such as the Project review. An `h2` is a section with the rule above it, and it has the spacing of [Spacing and layout](#spacing-and-layout), as each table has. Each table is in a scroll box (T7) and follows T2 to T4. A Markdown table has no caption, so the name of its box is `Table` and its number on the page. The `<code>` of a code block scrolls in its screen panel and has the name `Code block` and its number. The images of one paragraph, such as badges, stand in a row. A picture pair (D3) is one picture, in the theme of the page. The footer has the link `Report a mistake` (P7). It fills the bug form of the repository when there is one. A site with no repository address or no address of its own has no such link. The 404 page is `404.html`, in the frame `phosphor-not-found` with a drawing (D8) and a button to the home page. Its links start at the root of the site, because GitHub Pages gives this file for an address at each depth. It has no link to report a mistake, because the reader entered the address of the page. `AGENTS.md`, `CLAUDE.md` and `GEMINI.md` are no pages of a site. A GitHub alert is a callout on `color.surface` with the border of a quotation, and its name is its title in `color.phosphor`. The hand-written `src/devops_cli/design/css/docs-site.css` holds the frame. It reads only token variables, and its only literal sizes are 0.875 em for inline code and the size of the window. `devops_cli.design.docs_site_css()` gives the token layers, `phosphor.css` and the frame as one text, and the build writes that text to `assets/design/site.css`. A page loads the font link of [Type](#type), then the stylesheet of the UI bundle, then `assets/design/site.css`. The rules of the bundle that apply to such a page are in cascade layers, so the rules of the frame win. The bundle draws only the search field, the theme switch and the Mermaid diagrams. | #10937, #12139 (done), #12142 (done) |
| Mermaid | On github.com: no `init` directive, `classDef` or hex value, because GitHub draws its own light and dark themes. The one permitted `style` line is the dashed outline of D8. Use `flowchart`, labels in sentence case, and the [drawing rules](#drawing-rules) D4 to D6, D8 and D9. On the docs site: the theme `base`, with the theme variables read from the token CSS variables, drawn again when the theme changes. The site serves the library itself, at the version that `web/docs-site/package-lock.json` pins. On a site of the Vue renderer the bundle draws each diagram with `look` `classic`, which has no shadow, and gives it a number. A diagram keeps its size, so its text does not shrink, and it scrolls to the side in its own box. The name of the box is `Diagram`, its number and the nearest heading before it, such as `Diagram 1: The parts`. The source of the diagram is in a closed box after it, which a screen reader reaches. A diagram that is not drawn stays a code block. | #4755 (done), #11763 (done), #11807 (done), #12140 (done) |
| Drawings, facts and pages | The [drawing rules](#drawing-rules), the [fact rules](#fact-rules) and the [page rules](#page-rules) apply to each new artifact. A published document, site or page gets them with its own item. D4 and D5 apply to the published documents of a repository, and not to a text that only agents read. | #12139 (done), #12142 (done), #12140 (done), #12141 |
| README, docs, issues and pull requests | Headings in sentence case. Table rules T5, T8 and T9. Captions as C3 says. Charts as `<picture>` with a light and a dark SVG source and alt text. GitHub alerts `NOTE`, `WARNING` and `CAUTION` for callouts. Static badges in `5f5f59`. `CHANGELOG.md` stays with release-please. | #4605, #8880 |
| Labels | One color for each label family, from the light token hex: priority p0 `color.status.error`, p1 `color.status.warn`, p2 `color.accent`, p3 `color.fg-muted`; the types `cat.1`, `cat.2`, `cat.3` and grays; other families gray. No brand colors. A test checks each label color against the light tokens. | #4652 (done) |
| Grafana | The default theme is `system`. Colors as [Grafana](#grafana) and C14 say. Each panel has a unit (C4, one unit id for each quantity), a title in sentence case and a description. Each panel with a query target sets `fieldConfig.defaults.noValue` so that a reader sees what it shows when its query returns no series (#9527, #9727). The linter checks the colors, the units and the empty case of the own dashboards. The dashboards copied from upstream stay as they are published: the linter takes a dashboard with a `gnetId` or the tag `upstream` as a copy (#7942). The dashboard of a Kubernetes service comes from one template, `devops_cli.grafana.service_dashboard`: `devops grafana dashboards generate <spec_file>` builds each spec into `<uid>.json` and `<uid>-rules.yaml` (with optional `burn_rate_alerts = true` for `google-28d` multiwindow burn-rate alerts) in the [Grafana layout](#spacing-and-layout) and C12, with the Grafana Foundation SDK and the token colors, and `--check` detects drift (#9141). The check also fails and names a generated file in the spec folder that no `[[service]]` table produces: a dashboard JSON file with `generated` in its `tags`, or a rule file whose name ends with `-rules.yaml` (#10530). The SLO window rolls (default 28 days), so the budget chart shows the budget left of the window before each point, with the warn line at 25 % and the line at 0 %, which a steady 1x burn holds. The template and `k8s/devops/dashboards/devops-cli.json` draw the syncs of Argo CD and the critical alerts that fire as annotation lines, from two Prometheus queries (#5261). Known gap: Grafana shows the annotation text only on hover, so these lines do not meet the label above the plot of C8, and they do not meet C11 ("No information is only in a hover"). | #8879, #4762, #5184, #9141, #10530 |
| Service dashboard | The Grafana layout of [Spacing and layout](#spacing-and-layout) and C12: the SLO row, the row of burn rate and budget, the row of golden signals, then the jobs table and the logs. A spec with `latency_panel = false` leaves out the Latency panel and its latency queries (#8873). The field `latency_unit` (`s`, `ms` or `us`) names the unit of the latency buckets, and the panel shows seconds (#10397). A spec with `latency_mean = true` shows the mean from the `_sum` and the `_count` of the histogram in place of the quantiles (#10457). A spec with `latency_holds_failed = true` has a `latency` that holds failed requests too, and the title and the description of the panel do not say "successful" (#10500). The field `kind` names the kind of the workload, `Deployment` by default, and gives the matcher of its pods for the saturation, capacity and log queries (#10393). The field `pods` gives a pattern of the pod names in place of it, for pods that no kind names (#10458). The saturation, request, limit and headroom queries read the limits and the requests of the regular containers (`kube_pod_container_resource_{limits,requests}`) and of the init containers (`kube_pod_init_container_resource_{limits,requests}`), and each family joins the running state of its own container (#10493). A spec with `repo` puts the repository first in the tags and adds the link of the row Dashboard folder (#9524). A spec with `jobs = true` also gets the row Service jobs, with the table `Service jobs: branch, worktree and state`, the panel `Work log: lines of the selected job` and the variables repo, item and job. The panels read the `kube_job` series of kube-state-metrics with the four Job labels and the two Job annotations of `devops_cli.k8s.cluster_job`, and a test fails when a query reads a name that the Service does not set. dan-petty/homelab holds the kube-state-metrics allowlists and the spec of the Roadmap Service, and its `k8s/README.md` describes the generated dashboards of the environment. | #3655, #4621, #8873, #10393, #10397, #10493 A spec with `roadmap_api_url` adds a second link, `Open the run record`, to the job column of the jobs table (#7272). |
| Dashboard folder | Each repository that runs workloads has one Grafana folder, `dan-petty/<repo>`, with the SLO dashboard of each of its Services first and its telemetry dashboards after. Platform dashboards of the cluster are in the folder `Platform`. Each dashboard of a repository folder has: the repository as its first tag, then its role (`slo` or `telemetry`); one link of the type `dashboards` with `tags: [<repo>]`, shown as a dropdown, that keeps the time range and the variables (a new dashboard of the folder shows in all others with no edit, and a hand-written link to one dashboard is not used); `timezone` `utc`; a `refresh` of 1 m or slower; and a description. `devops grafana dashboards lint` gives a warning for each missing part on a dashboard that is not an upstream copy (#9524). | #9524 |
| Start page | The start page is the Vue start page in dan-petty/homelab (`dan-petty/homelab#1491`). Homelab does not use Homepage. The design base reaches the page through `devops design export` (`dan-petty/homelab#1979`). | #11017 |
| Hosted service UIs | Apply design tokens only through upstream-supported options: generated CSS bundles under `src/devops_cli/design/hosted/` (`argocd.css` with standalone `-light`/`-dark` variants and `gitea.css` as an override on the built-in theme) for UIs with custom CSS support, `system` or `auto` defaults where supported, and no CSS-injecting proxy, patched image, or fork. Each map shows `color.phosphor` on the selected item of a navigation. The Gitea map puts `color.screen` behind the console and the code view ([Phosphor colors of the hosted maps](#phosphor-colors-of-the-hosted-maps)). Cluster settings stay in `dan-petty/homelab#294` (Argo CD) and `dan-petty/homelab#1031` (Gitea). See [Hosted service UIs](#hosted-service-uis). | #5186, #8882, #8905, #10920, #12143 |
| Reports | Static HTML shell with semantic fallback and JSON payload hydrated by the shared Vue 3, Hummingbird (`@hummingbirdui/hummingbird`), OpenUI (`@openuidev/vue-lang`), and Chart.js bundle hosted under `assets/ui/` and `assets/vendor/` ([ADR 0075](adr/0075-vue-hummingbird-and-openui-build-web-uis.md)). Works offline over `file://` and under strict `script-src 'self'` CSP with no external URLs. The stylesheet of the bundle, `assets/ui/devops-ui.css`, is the build of `web/src/styles.css` (`make web-ui`). That file holds no color and no font of its own. It imports the four token CSS files that Style Dictionary builds from `design/tokens/`, so the bundle declares each token variable one time for each theme selector. It maps the theme variables of Tailwind CSS v4 and of Hummingbird to the token variables. The font keys map to `font.family.sans`, `font.family.serif` and `font.family.mono`. Each weight of 500 or less maps to `font.weight.regular`, and each weight of 600 or more maps to `font.weight.semibold`. Each radius key maps to `radius.sm`. The backgrounds map to `color.bg`, `color.surface` and `color.border`. The text colors map to `color.fg` and `color.fg-muted`. The borders map to `color.border` and `color.border-strong`. The role `primary` maps to `color.accent`, and the role `secondary` maps to `color.phosphor`. The roles `danger`, `warning` and `success` map to the status colors and their tints. The role `info` maps to `color.status-info`, `neutral` maps to `color.fg` and `inverse` maps to `color.bg`. Hummingbird sets its colors again for the dark variant. Thus the color map is one rule of the theme layer after the rules of Hummingbird, and it gives the two themes. A badge has `radius.sm`. A label pill and the key in use of the theme switch have `color.phosphor` on `color.surface`. The report components are `.report-topbar`, `.section-nav`, `.kpi-grid`, `.slo-band`, `.chart-card`, `.status-mark`, `.label-pill`, `.empty-state` and `.coverage-details`. Each one reads the same color, font and radius variables in `web/src/styles.css`, in the bundle and in `src/devops_cli/design/css/report.css`. A test compares the three. The ast-grep rules `css-color-literal` and `css-font-literal` refuse a color literal and a font name in the two stylesheets. The page loads no web font, so the reader sees the first installed face of the font stack. A test of the job Browser opens a generated project review at 400 px and 1280 px in both themes. The page does not scroll sideways, and each theme variable has the value of its token variable. The contrast check of the docs site (the axe rule `color-contrast`, 4.5:1 or more) passes. | #10020, #10090, #10919, #12141 |
| Content-store indexes | Bucket root, content-kind directory, and per-repository window lists styled with the shared Hummingbird + Vue + OpenUI bundle (`assets/ui/devops-ui.css` and `assets/ui/devops-ui.iife.js`) with semantic HTML fallback. The colors, the fonts and the radii are those of the row "Reports". The bundle is the build of `web/src/styles.css`. That file maps the theme to the token variables of `design/tokens/` and holds the report components of `src/devops_cli/design/css/report.css`. The test of the job Browser opens the index of the project reviews also, with the same checks. | #10090, #10919 |
| HTML artifacts of agents | Standalone agent artifacts may continue to inline `report_css()` from `devops_cli.design` ([guideline](guidelines/agent-html-artifacts.md)) or adopt the Vue + Hummingbird + OpenUI stack ([ADR 0075](adr/0075-vue-hummingbird-and-openui-build-web-uis.md)). The two ways read one source. `report_css()` is the four token CSS files of `design/tokens/` and then `src/devops_cli/design/css/report.css`. The bundle is the build of `web/src/styles.css`, which imports the same token CSS files. The report components of the row "Reports" read the same token variables in the two stylesheets. | #4754, #10090, #10919 |
| Charts in code | Altair with vl-convert, as the optional extra `report`. The Vega-Lite config of each theme reads the tokens and holds no literal color or size. Each chart renders as a light and a dark SVG, with text kept as text. | #4758 |
| Terminal (Rich) | One theme maps the roles to ANSI color names: `status.ok` green, `status.warn` yellow, `status.error` bold red, `status.info` default, `muted` dim, `accent` cyan. Each status prints a mark and a word. One severity map. `NO_COLOR` keeps bold and the words. | #4748, #4760 |
| Terminal (Textual) | The themes `devops-light` and `devops-dark` read the token JSON. Each status dot has a word. | #4748 |
| Terminal charts | C13 applies to each change of a terminal chart. | - |

## Hosted service UIs

Inventory of look-and-feel options supported by the upstream releases deployed through cluster ingress (#5186, #8882, #8905; cluster settings tracked in `dan-petty/homelab#294` for Argo CD and `dan-petty/homelab#1031` for Gitea and the start page).

A repository takes the stylesheet of a service with `devops design export --service <service> --out <dir>` and checks its copy with the option `--check` ([Use the CSS in another repository](#use-the-css-in-another-repository)). The export does not write the standalone files `argocd-light.css` and `argocd-dark.css`.

The start page of dan-petty/homelab is a Vue page (`dan-petty/homelab#1491`), so homelab loads no bundle of Homepage. The design base reaches the page through `devops design export`. `dan-petty/homelab#1979` is the item for the styles that dan-petty/homelab holds: the copy of `argocd.css` and the styles of the start page.

| Service | Supported option | Source | Decision |
| :--- | :--- | :--- | :--- |
| Argo CD | Custom CSS via `ui.cssurl` in `argocd-cm` ConfigMap | [Argo CD custom styles](https://argo-cd.readthedocs.io/en/stable/operator-manual/custom-styles/) | Generate `argocd.css`, `argocd-light.css`, and `argocd-dark.css`. `argocd.css` reads the class `theme-dark` that Argo CD sets, and not the system theme ([Theme and login page of Argo CD](#theme-and-login-page-of-argo-cd)) |
| Gitea | Built-in `gitea-auto` theme (`DEFAULT_THEME = gitea-auto`) and custom CSS override in `templates/custom/header.tmpl` (served file name must not start with `theme-`, because `services/webtheme/webtheme.go:35-36` lists each `theme-*.css` file in `public/assets/css` as a theme) | [Gitea look and feel](https://docs.gitea.com/administration/customizing-gitea#customizing-the-look-of-gitea) and [other additions](https://docs.gitea.com/administration/customizing-gitea#other-additions-to-the-page) | Generate `gitea.css` scoped to `gitea-light`, `gitea-dark`, and `gitea-auto` on top of the built-in theme |
| Grafana | `[users] default_theme = system`; custom white-labeling requires Grafana Enterprise | [Grafana configuration](https://grafana.com/docs/grafana/latest/setup-grafana/configure-grafana/#default_theme) | Set `default_theme = system`; keep dashboard colors under the Grafana row (`#4762`) |
| Open WebUI | `WEBUI_NAME` and `EXTERNAL_PWA_MANIFEST_URL`; no theme env option or custom CSS option without an image build | [Open WebUI env configuration](https://docs.openwebui.com/reference/env-configuration/) | Keep the published theme (a new browser starts on System) and set name settings only; no patched image |
| LiteLLM | `ui_theme_config` (`logo_url`, `logo_url_dark`, `favicon_url`) in proxy config or API; no custom CSS or palette option | [LiteLLM UI theme](https://docs.litellm.ai/docs/proxy/ui/ui_edit_logo) | Use logo and favicon settings only; no proxy CSS injection |
| Qdrant | Client-side Light, Dark, or System toggle in the Web UI Dashboard; no server config or custom CSS option | [Qdrant Web UI](https://qdrant.tech/documentation/web-ui/) | Stays as published |
| Mattermost | `ThemeSettings.DefaultTheme` (`MM_THEMESETTINGS_DEFAULTTHEME`) on Team Edition; `AllowedThemes` restrictions require Commercial editions | [Mattermost ThemeSettings](https://docs.mattermost.com/configure/site-configuration-settings.html#theme-settings) | Use supported Team Edition `DefaultTheme` option only; no patched image or custom CSS |
| Prometheus | Client-side Light, Dark, or System theme switcher in Prometheus 3 UI; no server config or custom CSS option | [Prometheus Web UI](https://prometheus.io/docs/prometheus/latest/getting_started/) | Stays as published |
| Traefik | Built-in `api@internal` dashboard with static light UI and no theme or custom CSS option | [Traefik dashboard](https://doc.traefik.io/traefik/operations/dashboard/) | Stays as published (no middleware CSS injection) |

### Theme and login page of Argo CD

The theme of Argo CD is a setting of the reader: light, dark or auto. Argo CD v3.6.6 writes the result as the class `theme-light` or `theme-dark` on an element in the page, also when the setting is auto (#11045).

- **Signal.** `argocd.css` has the light tokens on `:root` and the dark tokens on `:root:has(.theme-dark)`. It does not read the system theme. A page with no theme class is light. `argocd-light.css` and `argocd-dark.css` read no signal and keep one theme.
- **Native controls.** `color-scheme` is a token of the same rule as the colors. So the native controls and the scroll bars have the theme of the page.
- **Login page.** The login page is not inside the element of the theme class, and upstream gives it a white panel in each theme. The map puts `color.bg` behind the panel and the word between the two login ways. The labels are `color.fg-muted`, the buttons and links are `color.accent` and an error is `color.status.error`. Each text has 4.5:1 or more in each theme.
- **Fields of the login page.** A field is transparent, so the panel is its ground. Upstream holds the ground of a field that the browser filled for 5000 s. A field with its own ground keeps the old theme when the theme changes with the page open. A filled field gets the autofill color of the browser slowly. So its text is not readable when the light page stays open for about 45 minutes and then changes to the dark theme.
- **Filled fields of the other pages.** A field has the ground `color.bg`. When the theme changes with the page open, a filled field keeps the ground of the old theme. Its text is then not readable. This is a known limit (#11062).
- **Buttons.** On each page, an enabled button of the class `argo-button` has `color.bg` on `color.accent` with the focus. Under the pointer it is in inverse video: `color.bg` on `color.fg` (#11102).
  - An enabled split button and the clear buttons of the filters are filled buttons, also at rest. The split button has the same colors as the other buttons with the focus and under the pointer.
  - Three buttons keep the colors of upstream in each state. These are a pod log toggle that is on, a regex button with an invalid pattern and a disabled split button.
- **Links.** A plain link has `color.accent` in each state. The rule names the surfaces that hold plain links, because a rule for each link makes notices and banners worse. A breadcrumb, the log out button and a link to an application also have `color.accent`.
- **Menus.** A menu has `color.bg`, and a line of `color.border-strong` shows its edge. Its items have `color.fg` on `color.surface` with the focus or under the pointer. A disabled item has `color.fg-muted`. Upstream makes a menu white in both themes.
- **Texts under 4.5:1 (known limit).** These parts keep the colors of upstream (#11102). The values are samples from the pages of Argo CD v3.6.6.
  - A status link has 2.38:1 to 3.04:1 in the light theme. A failed one has 4.22:1 in the dark theme. A condition link has 1.69:1 (warning) in light and 2.66:1 (error) in dark. A revision link with no status color has 3.08:1 in light and 4.17:1 in dark with the focus or under the pointer.
  - The link of the page banner has 3.64:1, and the link of the clusters banner has 2.40:1.
  - In the light theme, the open tab has 2.27:1 and each other tab has 4.15:1. The number of the open page has 1.66:1 in the dark theme.
  - The menu button of a row has 3.08:1 in light and 4.17:1 in dark at rest. The button for more status details has 3.09:1 in dark at rest. The icon buttons of the tree have 3.09:1 or more at rest, and 2.49:1 or 2.81:1 under the pointer. The star of a favorite has 2.59:1 in the light theme. The close button of a sliding panel has 2.05:1 under the pointer.
  - The regex button of a list has 3.04:1 when its pattern is invalid.
  - A disabled button or page link can also be under 4.5:1.
- **Focus outline.** A link or a button with the keyboard focus has the focus outline on each page. The map sets it with `!important`, because upstream removes the outline with `!important`. A mouse click shows no outline.
  - The outline is outside of the link or the button, so it covers no part of it. A focused button is above the next button.
  - The outline of one half of a split button is on the other half, which has the same color. A ring of `color.bg` shows the outline there (#11102).
  - Upstream gives its row links and its sidebar items an inside outline, and the map keeps that offset. On the open item, the outline covers the left mark. The colors of the item stay.
  - The outline is also inside for three groups of links, because a parent cuts an outside outline (#11093). These are the breadcrumbs, the links of the status panel and the application links of the resources table. In the status panel, the outline covers about 10 % of a link with a commit SHA. It covers more of a shorter link, for example 20 % of `main`. In the resources table, it covers up to 90 % of a name of one character.
  - The page cuts the outline in three other places (known limit). The link of the banner shows no side. A link that is longer than its table cell shows no right side. The menu button of a row shows no right side in three tables. These are the resources table, the resource list and a list of more than 50 applications.
- **Labels.** The label of a form field is `color.fg-muted`, and `color.accent` while its field has the focus. The fields in a source block of a new application and each revision field keep the label colors of upstream. Each label has 4.5:1 or more in each theme (#11093).
- **Sidebar.** The icon of an item has the color of the item. Upstream has a white icon for its dark sidebar, and the light sidebar of the map is almost white.
- **Order of the styles.** Argo CD loads the styles of the login page after the bundle. So each selector of the login page is stronger than the upstream rule.
- **Error page.** The error page has no theme class, but the background of the last page stays in the style attribute of the body. The map sets the background of the body with `!important`, because no selector wins against that attribute.

### Phosphor colors of the hosted maps

Each bundle holds the variables of the [phosphor layer](#phosphor-layer), because each config of `design/sd/hosted/` reads the full token file of its theme. A map reads a color of the layer only for a part that the option of its UI can show. The color keeps the use that the layer gives it (#10920).

- **Argo CD.** The file of `ui.cssurl` holds rules for the classes of the UI.
- **Gitea.** The custom CSS file of `header.tmpl` sets theme variables of Gitea. It holds a rule for a class only where Gitea has no variable.

| Token | Argo CD | Gitea |
| :--- | :--- | :--- |
| `color.phosphor` | The open page of the sidebar, text and left border (`.sidebar__nav-item--active`) | The open tab of a tab row (`.ui.secondary.pointing.menu .active.item`) |
| `color.amber` | - | - |
| `color.screen` | - | The console of the Actions view (`--color-console-bg`) and the code view (`--color-code-bg`) |
| `color.band` | - | - |
| `color.strip` | - | - |
| `color.hole` | - | - |
| `color.glow.text` | - | - |
| `color.glow.art` | - | - |
| `color.glow.screen` | - | - |

- **Selected item.** `color.phosphor` marks the open item of a navigation, as on the docs site. The item is on `color.bg` or on `color.surface`, so the text has 6.11:1 or more.
- **Screen of Gitea.** The console and the code view are the screen panel of Gitea. The map sets each console variable of Gitea 1.25 to 28 to a token. Console text is `color.fg`, `color.fg-muted` and `color.accent`. A line under the pointer and a menu are on `color.surface`, and the selected step is on `color.border`. The lowest ratio is 4.67:1 (light `color.fg-muted` on `color.border`). The ANSI colors of a log stay the colors of Gitea. Gitea 1.26 and later draw the same ANSI colors on a white console. In Gitea 1.26 to 28, the bundle variables `--color-syntax-comment`, `--color-syntax-string` and `--color-syntax-keyword` replace the Gitea variables of the same name. Thus a comment is `color.fg-muted`, a string is `color.accent` and a keyword is `color.fg`. Each other syntax color stays the color of Gitea.
- **No screen in Argo CD.** The log viewer of Argo CD is black or white from a setting of the reader (`pod-logs-viewer--inverted`). It colors each pod name in line for that setting. A token background cannot keep the contrast of those names.
- **Tabs of Argo CD.** The map does not change the tabs of Argo CD. argo-ui sets the background of the tab bar from the theme class of the reader (`.theme-light` or `.theme-dark`).
- **Colors with no hosted use.** `color.amber` is the color of modem lines and LEDs, and a hosted UI has no such part. A state keeps its status color. `color.band`, `color.strip` and `color.hole` draw the paper and the glass of the component `phosphor-screen`. The three glow colors draw the glow of the headings and the line art of `phosphor.css`. A map adds no element and no component, so no map reads these colors.
