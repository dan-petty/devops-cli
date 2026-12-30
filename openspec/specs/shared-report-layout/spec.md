# shared-report-layout Specification

## Purpose

Provide the shared token-driven stylesheet bundle (`report_css`), HTML report Jinja2 outline (`render_report`), and agent artifact guidance for `devops-cli` HTML reports and artifacts.

## Requirements

### Requirement: Token-only stylesheet
`src/devops_cli/design/css/report.css` SHALL use only token CSS variables for each color, font, size, space and width. Its report components SHALL read the same color, font and radius variables as the same components of `web/src/styles.css`.

#### Scenario: No color literal
- **WHEN** `uv run pre-commit run ast-grep-scan --all-files` runs the `css-color-literal` ast-grep rule over `src/devops_cli/design/css/report.css`
- **THEN** the rule reports 0 findings

#### Scenario: No font name
- **WHEN** `uv run pre-commit run ast-grep-scan --all-files` runs the `css-font-literal` ast-grep rule over `src/devops_cli/design/css/report.css`
- **THEN** the rule reports 0 findings

#### Scenario: Report components use one token source
- **WHEN** `uv run pytest tests/design/test_web_theme.py` compares the rules of `.report-topbar`, `.section-nav`, `.kpi-grid`, `.slo-band`, `.chart-card`, `.status-mark`, `.label-pill`, `.empty-state` and `.coverage-details` in `src/devops_cli/design/css/report.css`, in `web/src/styles.css` and in the bundle `devops-ui.css`
- **THEN** each component reads the same color, font family and radius variables in the three files, and only the grids `.kpi-grid` and `.slo-band` read none

### Requirement: Inline CSS bundle
`devops_cli.design.report_css()` SHALL return the four token CSS files in cascade order and then `report.css`, in one string.

#### Scenario: Bundle holds both parts
- **WHEN** `uv run pytest tests/design/test_report_css.py::test_bundle_order` calls `report_css()`
- **THEN** the string ends with the text of `report.css`, and the `:root` block, the `@media (prefers-color-scheme: dark)` block and the `:root[data-theme="dark"]` block come before it in that order

### Requirement: Report outline
The Jinja2 template SHALL render a title, a byline with version or period, commit and UTC time, a summary, numbered sections, an appendix "Method and data", and a postmortem section only when the period has an incident.

#### Scenario: Postmortem only with an incident
- **WHEN** `uv run pytest tests/design/test_report_template.py::test_postmortem_only_with_incident` renders the template with a period that has no incident, and again with a period that has one
- **THEN** the first page has no postmortem section and the second page has one, and both pages hold the title, the byline, the numbered sections and the appendix

### Requirement: Rules-only tables and captions
A table SHALL have a 2 px rule under its header, a 1 px rule under each body row, no vertical rule and no fill, and its caption SHALL sit above the table and outside its scroll box.

#### Scenario: Table markup
- **WHEN** `uv run pytest tests/design/test_report_template.py::test_table_markup` parses the rendered sample report and reads `report.css`
- **THEN** each table sits in an element with `tabindex="0"` and `role="region"`, its `Table N-M.` caption is the previous sibling of that element, and `report.css` holds the 2 px header rule and 1 px row rule with no vertical rule or fill

### Requirement: Status marks
A status mark SHALL be an inline SVG shape with a word: a circle with a check for "OK", a triangle with "!" for "Warn", a hexagon with "x" for "Fail", a square with "i" for "Info" and a dashed circle for "Not known".

#### Scenario: Each status mark
- **WHEN** `uv run pytest tests/design/test_report_template.py::test_status_marks` renders a sample report with each status
- **THEN** each status shows the named SVG shape and its word

### Requirement: SLO tiles
An SLO tile SHALL show a 36 px number and a status mark with a word.

#### Scenario: SLO tile
- **WHEN** `uv run pytest tests/design/test_report_template.py::test_slo_tile` renders a sample report with an SLO tile
- **THEN** the tile holds the class for a 36 px number and a status mark

### Requirement: Scroll boxes for code blocks
The template SHALL put each code block in a scroll box with `tabindex="0"`, `role="region"` and a label.

#### Scenario: Code block scroll box
- **WHEN** `uv run pytest tests/design/test_report_template.py::test_code_scroll_box` renders a sample report with a code block
- **THEN** the code block sits in an element with `tabindex="0"`, `role="region"` and an `aria-label`

### Requirement: Margin notes and breakpoints
`report.css` SHALL use `breakpoint.md` (`40rem`) and `breakpoint.lg` (`75rem`) for each `@media` width, and SHALL place margin notes in a `15rem` column at `75rem` and wider and inline below that width.

#### Scenario: Margin note media query
- **WHEN** `uv run pytest tests/design/test_report_css.py::test_margin_note_column` reads `report.css`
- **THEN** each `@media` width is `40rem` or `75rem`, a media query at `75rem` sets the margin note column to `15rem`, and the base rule places margin notes inline

### Requirement: Theme attribute
The template SHALL set `data-theme` on `<html>` when the render context gives a theme, and omit it otherwise.

#### Scenario: Theme attribute
- **WHEN** `uv run pytest tests/design/test_report_template.py::test_theme_attribute` renders the template with and without a theme
- **THEN** the page with a theme has `data-theme="light"` or `data-theme="dark"` on `<html>`, and the page without a theme has no `data-theme` attribute

### Requirement: Fonts link
The template SHALL include a link to the Google Fonts css2 API for Source Serif 4, Source Sans 3 and Source Code Pro with `display=swap`.

#### Scenario: Google Fonts link
- **WHEN** `uv run pytest tests/design/test_report_template.py::test_fonts_link` parses the rendered sample report
- **THEN** the page holds a `<link>` to `https://fonts.googleapis.com/css2` with the three families and `display=swap`

### Requirement: Agent guideline
The guideline page SHALL tell an agent to inline `report_css()` in each HTML artifact and to load the Source faces from Google Fonts.

#### Scenario: Guideline content
- **WHEN** `uv run pytest tests/invariants/test_guidelines.py::test_agent_html_artifacts` reads `docs/guidelines/agent-html-artifacts.md`
- **THEN** the page names `report_css()`, the Google Fonts css2 API and `display=swap`, and `docs/guidelines/index.md` links to the page
