## MODIFIED Requirements

### Requirement: The docs theme reads only token variables
The hand-written docs theme CSS SHALL set each theme value from a design token variable, and SHALL hold no color literal.

#### Scenario: Each declaration reads a token
- **WHEN** `uv run devops docs site build --strict` builds the site with `docs/assets/css/site/theme.css` and `uv run pre-commit run ast-grep-scan --all-files --hook-stage manual` scans the docs theme tree
- **THEN** custom color variables resolve under `[data-md-color-scheme="default"]` and `[data-md-color-scheme="slate"]` from declared design tokens with zero findings

#### Scenario: The color literal rule reports no finding
- **WHEN** A developer runs `uv run pre-commit run ast-grep-scan --all-files`, which scans the docs theme tree with the rule css-color-literal
- **THEN** The check reports 0 findings

### Requirement: The contrast of each text pair of the docs theme
Each text pair of the docs theme MUST have a contrast of 4.5:1 or more in the light and in the dark scheme.

#### Scenario: Body, muted, link and code pairs in both schemes
- **WHEN** `uv run devops docs site build --strict` builds the site and `uv run python .github/scripts/docs_theme_check.py` checks both light and dark schemes
- **THEN** Every computed text pair passes the 4.5:1 WCAG 2.2 contrast threshold with zero violations

### Requirement: The slate scheme takes the dark tokens
The docs dark token CSS SHALL apply the dark values when the page sets data-md-color-scheme to slate, and the site SHALL select slate from the system dark preference until the reader picks a theme.

#### Scenario: The dark token selector
- **WHEN** `uv run devops docs site build --strict` builds the site with `docs/assets/css/tokens-dark-docs.css`
- **THEN** the dark token declarations apply under `[data-md-color-scheme="slate"]` matching `body` with no `:root` selector

#### Scenario: The system dark preference
- **WHEN** The Docs Site Build job runs `uv run python .github/scripts/docs_theme_check.py` on the built site, with the dark color scheme of the browser and no stored choice
- **THEN** The body element of each page that the check opens carries `data-md-color-scheme` `slate`, and with the light color scheme it carries `default`

### Requirement: The three Source faces load
The docs site SHALL load Source Serif 4, Source Sans 3 and Source Code Pro through one request of the Google Fonts css2 API with display=swap, and SHALL set Source Serif 4 on the reading text, Source Sans 3 as the text face of the theme and Source Code Pro as the code face.

#### Scenario: The font request and the font rules
- **WHEN** `uv run devops docs site build --strict` builds the docs site with `docs/assets/css/site/theme.css`
- **THEN** the built CSS loads Source Serif 4, Source Sans 3, and Source Code Pro via css2 with `display=swap` and assigns `--font-family-sans`, `--font-family-mono`, and `--font-family-serif`

#### Scenario: One font request on a built page
- **WHEN** A developer runs `uv run devops docs site build --strict`
- **THEN** The build exits 0, and each built page holds no font link of the theme, so the css2 request of the docs theme CSS is the one font request

### Requirement: The focus outline of the docs site
Each focusable element of the docs site SHALL show a 2 px accent outline with a 2 px offset.

#### Scenario: The focus-visible rule
- **WHEN** `uv run devops docs site build --strict` builds the docs site and `uv run pre-commit run ast-grep-scan --all-files --hook-stage manual` scans `docs/assets/css/site/theme.css`
- **THEN** the focus-visible rule uses `var(--border-width-focus)` (2px) solid `var(--color-focus)` with offset `var(--border-width-focus)` and zero color-literal findings

### Requirement: The breakpoints and the caption classes of the docs theme
The docs theme CSS SHALL use only the breakpoints 40rem and 75rem, SHALL set the reading text to the size token font.size.md under 40rem and to font.size.lg from 40rem, and SHALL provide the figure caption class and the table caption class of the design spec.

#### Scenario: Each media query width
- **WHEN** `uv run devops docs site build --strict` builds the docs site from `docs/assets/css/site/theme.css`
- **THEN** every media breakpoint resolves at `40rem` or `75rem`

#### Scenario: The size of the reading text
- **WHEN** The Docs Site Build job runs `uv run python .github/scripts/docs_theme_check.py` on the built site
- **THEN** The reading text of each page that the check opens is 16 px at the width 400 px and 18 px at the width 1280 px

#### Scenario: The caption class declarations
- **WHEN** `uv run devops docs site build --strict` builds the docs site and `uv run pre-commit run ast-grep-scan --all-files --hook-stage manual` checks `docs/assets/css/site/theme.css`
- **THEN** figure and table caption classes use `var(--font-size-sm)` and `var(--color-fg-muted)` with a bottom margin on table captions and zero color-literal findings

### Requirement: The syntax roles of the code blocks
The docs theme SHALL give each code class its syntax role: a comment in italics, a string, a keyword at weight 600, and all other code the foreground.

#### Scenario: The syntax declarations
- **WHEN** `uv run devops docs site build --strict` builds the docs site and `uv run pre-commit run ast-grep-scan --all-files --hook-stage manual` checks `docs/assets/css/site/theme.css`
- **THEN** syntax classes map to `--color-syntax-comment`, `--color-syntax-string`, `--color-syntax-keyword`, and `--color-fg` with zero color-literal findings
