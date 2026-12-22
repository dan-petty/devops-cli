## ADDED Requirements

### Requirement: The stage gives the Zensical site the phosphor stylesheet

The stage of `devops docs site build` SHALL write `phosphor.css` of the design package to `docs/assets/css/phosphor.css` of the staged pages when `extra_css` of `zensical.toml` names that path. The repository SHALL hold no file at that path. `zensical.toml` of devops-cli SHALL load the three token files, that stylesheet and `docs/assets/css/site/theme.css` in that order.

#### Scenario: The stage writes the stylesheet of the design package

- **WHEN** `stage_site()` stages a repository with `extra_css = ["docs/assets/css/phosphor.css"]` in its `zensical.toml`
- **THEN** the staged pages hold `docs/assets/css/phosphor.css` with the text of `export_text("phosphor.css")`

#### Scenario: A site that does not name the stylesheet gets no file

- **WHEN** `stage_site()` stages a repository with no `extra_css` in its `zensical.toml`
- **THEN** the staged pages hold no `docs/assets/css/phosphor.css`

### Requirement: Each page of the Zensical site has the phosphor page frame

Each page of the Zensical site of devops-cli SHALL hold the brand with its cursor, the section rule with the kicker `$ cat` and the path of its source file, and the 88x31 button of the footer. Each code block SHALL be a screen panel. The 404 page SHALL hold the classes `phosphor-not-found` and `phosphor-screen`.

#### Scenario: The layout check fails when a part of the frame is missing

- **WHEN** `.github/scripts/docs_theme_check.py` opens the home page, the documentation overview, `docs/DESIGN/` and `docs/CLI_REFERENCE/` of the built site at 400 px and 1280 px in the light and the dark color scheme
- **THEN** each view has no sideways scroll, has each text pair at 4.5:1 or more, holds the brand in Source Code Pro, the kicker `$ cat <path>.md` and the 88x31 button, holds no code block outside a screen panel, and shows the open page of the navigation in `color.phosphor` on no background

#### Scenario: The 404 page has its frame

- **WHEN** `.github/scripts/docs_theme_check.py` reads `404.html` of the built site
- **THEN** it fails when the page does not hold the class `phosphor-not-found` or the class `phosphor-screen`

### Requirement: The theme stylesheet of the Zensical site holds tokens only and gives each token its size in px

`docs/assets/css/site/theme.css` SHALL hold no color literal and no `@media` width other than 40rem and 75rem. It SHALL keep the root font size at 125 %, and it SHALL give each token with a length in rem, divided by 1.25, to the elements of the page under the name of the token.

#### Scenario: A token with a length in rem has its line

- **WHEN** `tests/docs/test_site_theme.py` reads `tokens-base.css`, `tokens-light.css` and `tokens-dark-docs.css`
- **THEN** `theme.css` holds `--docs-<name>: calc(var(--<name>) / 1.25);` and `--<name>: var(--docs-<name>);` for each token with a length in rem that is not a breakpoint

#### Scenario: A component has the size of its tokens in the page

- **WHEN** Google Chrome opens a built page at 400 px or at 1280 px
- **THEN** an element with the width `var(--space-6)` in the text column is 24 px wide

#### Scenario: The text of a code block passes the contrast on a screen panel

- **WHEN** `tests/docs/test_site_theme.py` computes `color.fg` and the three syntax colors on `color.screen` and on `color.band` in the light and the dark theme
- **THEN** each ratio is 4.5:1 or more
