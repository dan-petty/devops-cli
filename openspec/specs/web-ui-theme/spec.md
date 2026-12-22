# web-ui-theme Specification

## Purpose

The stylesheet of the shared web UI bundle takes each color, each font and each radius from the design token CSS variables, so a report, a content-store index and the docs search have the look of the other pages of the project.

## Requirements

### Requirement: Web theme uses design variables
`web/src/styles.css` SHALL map the color, font family, font weight and radius variables of the theme of Tailwind CSS v4 and of Hummingbird to the design token CSS variables, the colors of the phosphor layer included. It SHALL hold no color literal and no font name.

#### Scenario: No raw color or font literal in the web theme
- **WHEN** `uv run pre-commit run ast-grep-scan --all-files` scans `web/src/styles.css` with the rules `css-color-literal` and `css-font-literal`
- **THEN** the rules report 0 findings

#### Scenario: A font name is a finding
- **WHEN** `uv run ast-grep test --skip-snapshot-tests` runs the cases of the rule `css-font-literal`
- **THEN** a font name in `font-family`, in the `font` shorthand, in a fallback of `var()` and in a font key of the theme is a finding, and a token variable and `inherit` are not

#### Scenario: Each variable of the stylesheet is a design variable
- **WHEN** `uv run pytest tests/design/test_web_theme.py` reads each `var()` and each custom property of `web/src/styles.css`
- **THEN** each `var()` reads a variable of the token CSS, no `color-mix()` call makes a color, each custom property has the value of one token variable, and the file sets the 47 color variables, the 3 font keys, the 9 font weights and the 8 radius keys of the theme

### Requirement: Web bundle reads one token source
The bundle `assets/ui/devops-ui.css` SHALL declare the design token CSS variables as its one source for colors, fonts and radii, and its theme variables and report components SHALL read them with `var()`.

#### Scenario: Bundle contains one token source
- **WHEN** `uv run pytest tests/design/test_web_theme.py` reads the packaged `devops-ui.css`
- **THEN** the bundle declares each color, font and radius token as often as the four token CSS files, a theme variable with the name of a token has no value of its own, and the last value of each theme variable is the token variable of `web/src/styles.css`

### Requirement: Report and index pass contrast in both themes
A generated report and a generated content-store index SHALL pass the contrast check of the docs site in the light and the dark theme.

#### Scenario: Docs-site contrast check on report and index
- **WHEN** the test of `tests/design/test_web_theme.py` with the mark `browser` opens a generated project review and a generated content-store index in Google Chrome at 400 px and 1280 px in the light and the dark color scheme, and runs `contrast_pairs` and `contrast_failures` of `.github/scripts/docs_theme_check.py`
- **THEN** the check finds a text pair and no pair under 4.5:1, the page does not scroll sideways, each theme variable of the root element has the value of its token variable, and the page color, the text color and the first font are those of the tokens of the theme

### Requirement: Design spec rows name the mapping
The rows "Reports", "Content-store indexes" and "HTML artifacts of agents" of `docs/DESIGN.md` SHALL name the design variable mapping.

#### Scenario: Design spec rows name the mapping
- **WHEN** `uv run pytest tests/design/test_web_theme.py` reads the three rows of `docs/DESIGN.md`
- **THEN** each row names `web/src/styles.css`, `src/devops_cli/design/css/report.css` and the token source `design/tokens/`
