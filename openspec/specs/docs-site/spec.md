# docs-site Specification

## Purpose

Keep Mermaid diagrams rendered, theme-aligned with the design tokens, and authored with the `flowchart` keyword on the docs site and in repository documents.

## Requirements

### Requirement: Docs site renders Mermaid diagrams
The docs site SHALL render every Mermaid diagram block as an SVG element in both the light and dark color schemes, leaving no block as unrendered text.

#### Scenario: Headless check of the built docs site
- **WHEN** `uv run devops docs site build --strict` builds the site and `.github/scripts/docs_theme_check.py` loads each built page containing a Mermaid block in light and dark schemes
- **THEN** each page renders one SVG element per Mermaid block and leaves zero `pre.mermaid` elements

### Requirement: Diagram node fill follows the surface token
`docs/assets/css/site/theme.css` SHALL map Zensical Mermaid node background properties to `--color-surface` and border/text/edge properties to the corresponding design token variables in both color schemes.

#### Scenario: Node fill matches the surface token
- **WHEN** `.github/scripts/docs_theme_check.py` reads the computed fill of rendered diagram nodes in the light scheme
- **THEN** the computed fill equals the computed value of `--color-surface`

### Requirement: Theme change redraws diagrams
Mermaid diagrams on the docs site SHALL reflect the dark `--color-surface` value when the theme toggles from light to dark.

#### Scenario: Theme toggle updates diagram fills
- **WHEN** `.github/scripts/docs_theme_check.py` loads a Mermaid page in the light scheme and switches the active palette to dark
- **THEN** the rendered diagram SVG stays present and its computed node fill equals the dark `--color-surface` value

### Requirement: Mermaid flowchart keyword migration
Every Mermaid flowchart block in tracked Markdown files SHALL start with `flowchart` and MUST NOT start with `graph`.

#### Scenario: Hook scan finds no graph headers
- **WHEN** `uv run pre-commit run pygrep-mermaid-graph --all-files` runs over tracked files
- **THEN** the hook exits 0 with zero matches

### Requirement: Pre-commit hook rejects graph headers
`.pre-commit-config.yaml` SHALL define local hook `pygrep-mermaid-graph` with `language: pygrep`, `--multiline`, `types: [markdown]`, and `stages: [pre-commit, manual]` to fail on ` ```mermaid\s+graph\b`.

#### Scenario: Hook rejects a graph block
- **WHEN** `uv run pre-commit run pygrep-mermaid-graph --files <temp-md-file>` runs on a Markdown file starting a Mermaid fence with `graph TD`
- **THEN** the command exits nonzero and names the file

### Requirement: Optional Project review navigation link
`devops docs site build` SHALL accept `--project-review-url` (passed from `vars.PROJECT_REVIEW_URL` in `.github/workflows/pages.yml`) and append a `Project review` external nav link in staged `.nav.yml` only when non-empty.

#### Scenario: Nav link included when set and omitted when empty
- **WHEN** `stage_site` runs with a non-empty `project_review_url` and with an empty string
- **THEN** The staged `.nav.yml` includes `Project review` only in the non-empty build, and `actionlint`/`zizmor` pass on `.github/workflows/pages.yml`

### Requirement: Vue, Hummingbird, and OpenUI GitHub Pages site builder
`devops docs site build --renderer vue` SHALL build a static GitHub Pages site for any repository with or without `zensical.toml` or `.nav.yml`. The site SHALL hold the shared UI bundle (`assets/ui/devops-ui.css`, `assets/ui/devops-ui.iife.js`), the design stylesheet `assets/design/site.css`, `search-index.json`, `.nojekyll` and `devops-build-commit` meta tags. A page SHALL load only the Google Fonts stylesheet from another host.

#### Scenario: Minimal repository builds a complete Vue and Hummingbird Pages site
- **WHEN** `build_vue_docs_site()` runs on a repository containing `README.md` and `docs/guide.md` with no `zensical.toml` and no `.nav.yml`.
- **THEN** The output directory holds `index.html`, `docs/guide/index.html`, `search-index.json`, `.nojekyll`, and `assets/ui/devops-ui.{css,iife.js}`, holds zero `.md` files, loads no stylesheet and no script from another host but the Google Fonts stylesheet, rewrites relative `.md` links and non-published repo file links, and passes `--strict` validation.

### Requirement: The home page of the Vue site starts with its document

The home page that `devops docs site build --renderer vue` builds SHALL start its main part with the text of the home document. It SHALL hold no summary card, and its footer SHALL hold the version and the commit of the build.

#### Scenario: The home page holds no summary card

- **WHEN** `build_vue_docs_site()` runs on a repository that holds `README.md` and `version.txt`
- **THEN** the first element of the main part of `index.html` is the first heading of `README.md`, and the footer holds the version and the short commit

### Requirement: A repository keeps a root document out of its site

`devops docs site build` SHALL leave out each root document that the key `docs.unpublished` of the project profile names, with the two renderers. The site SHALL hold no page, no navigation entry and no search entry for the document, the build SHALL NOT need its file, and a link from a published page to it SHALL become a GitHub link at the build commit. A repository that names no document SHALL get each root document that it holds as a page.

#### Scenario: The Vue site leaves out a named document

- **WHEN** `build_vue_docs_site()` runs with `strict` on a repository that holds `README.md`, `CONTEXT.md`, `CHANGELOG.md` and `docs/guide.md`, and its project file sets `[docs] unpublished = ["CONTEXT.md"]`
- **THEN** the build passes with the pages of `README.md`, `CHANGELOG.md` and `docs/guide.md`, `search-index.json` and the home page hold no entry and no link for the page `CONTEXT/`, and the link of `README.md` to `CONTEXT.md` goes to the file on GitHub at the build commit

#### Scenario: A repository names no document

- **WHEN** `build_vue_docs_site()` runs on the same repository with no project file, and on it with `[docs] unpublished = []`
- **THEN** the two sites hold the same files, and the page `CONTEXT/` is one of them

#### Scenario: The Zensical stage leaves out a named document

- **WHEN** `stage_site()` runs on a repository whose project file sets `[docs] unpublished = ["CONTEXT.md", "SECURITY.md"]` and that holds no `SECURITY.md`
- **THEN** the stage holds the 5 other root documents, and the link of `README.md` to `CONTEXT.md` goes to the file on GitHub at the build commit

#### Scenario: The navigation file of a Vue site lists a document that is left out

- **WHEN** `.nav.yml` holds a group whose only entry is `CONTEXT.md`, the project file sets `[docs] unpublished = ["CONTEXT.md", "CHANGELOG.md"]`, and `build_vue_docs_site()` runs with `strict`
- **THEN** the build passes, and the home page holds no link to `CONTEXT/` and no heading of the group

### Requirement: The site refuses a name that it cannot leave out

The docs site build SHALL raise `DocsSiteError` before it writes a file when `docs.unpublished` holds the name `README.md`, which is the home page, or a name that is not a root document of the site and not one of `AGENTS.md`, `CLAUDE.md` and `GEMINI.md`. The error SHALL name the project file and SHALL hold the refused names in its details. It SHALL raise `ConfigurationError` and write no file when the project file is not valid.

#### Scenario: A name that is not a root document

- **WHEN** the project file sets `[docs] unpublished = ["NOTES.md"]` and `build_vue_docs_site()` or `stage_site()` runs
- **THEN** `DocsSiteError` has the code `DOCS_SITE_INVALID` and the details `{"refused": ["NOTES.md"]}`, and the output folder does not exist

#### Scenario: The home page

- **WHEN** the project file sets `[docs] unpublished = ["README.md", "CONTEXT.md"]`
- **THEN** `DocsSiteError` has the details `{"refused": ["README.md"]}`

#### Scenario: A project file that is not valid

- **WHEN** the project file holds the unknown key `[docs] unpublish = []` and `build_vue_docs_site()` or `stage_site()` runs
- **THEN** each raises `ConfigurationError` and writes no folder

#### Scenario: An instruction for agents

- **WHEN** the project file sets `[docs] unpublished = ["AGENTS.md"]` and `build_vue_docs_site()` runs
- **THEN** the build passes, and the site is the same as with no name

### Requirement: Each page of the Vue site has the phosphor page frame

Each page that `devops docs site build --renderer vue` builds SHALL have the menu bar, the section rule and the 88x31 button of the phosphor layer, and SHALL load `assets/design/site.css` after the stylesheet of the UI bundle. `assets/design/site.css` SHALL hold the text of `devops_cli.design.docs_site_css()`. Each code block SHALL be a screen panel, and each table SHALL be in a scroll box.

#### Scenario: A page holds the frame and the design stylesheet

- **WHEN** `build_vue_docs_site()` runs on a repository with the origin `https://github.com/example/frame-demo.git` that holds `README.md`, two other root documents and `docs/guide.md`
- **THEN** each page loads the Google Fonts link, `assets/ui/devops-ui.css` and `assets/design/site.css` in that order, holds a `phosphor-menu` with the brand `frame-demo` and a link `[G]itHub` to the repository, and holds a section rule with the kicker `$ cat` and the path of its document

#### Scenario: A code block is a screen panel and a table has a scroll box

- **WHEN** a document holds two code blocks and one table
- **THEN** its page holds two elements `<pre class="phosphor-screen docs-site__code">` and one element with the class `docs-site__table` around the table

#### Scenario: The frame has no sideways scroll in Google Chrome

- **WHEN** Google Chrome opens the home page of a built site at 400 px and at 1280 px in the light and the dark color scheme
- **THEN** the page has no sideways scroll and no console error, the navigation is left of the text at 1280 px and under it at 400 px, a long line scrolls in the screen panel of its code block, a table wider than the window scrolls in its box at 400 px, and each text of the frame has a contrast of 4.5:1 or more on its background

### Requirement: The frame of the Vue site keeps each scroll box and each heading in reach

Each box of a page that scrolls to the side, the `<code>` of a code block and the box of a table, SHALL take keyboard focus and SHALL have the role `region` and a name with its number on the page. From `breakpoint.md` a jump to a heading SHALL put the heading under the menu bar. The menu bar SHALL have the same height before and after the script of the UI bundle mounts the search field.

#### Scenario: A scroll box has a role and a name

- **WHEN** a document holds a code block, then a table, then a second code block
- **THEN** the elements of its page with `tabindex="0"` are, in this order, a `<code>` with `role="region"` and the name `Code block 1`, a `<div class="docs-site__table">` with `role="region"` and the name `Table 1`, and a `<code>` with `role="region"` and the name `Code block 2`

#### Scenario: A jump to a heading stops under the menu bar

- **WHEN** Google Chrome opens the home page with the fragment of a heading at 640 px and at 1280 px, in a window lower than the text after the heading
- **THEN** the page scrolls, and the top of the heading is at or under the bottom of the menu bar

#### Scenario: The menu bar keeps its height when the search field mounts

- **WHEN** Google Chrome opens the home page at 400 px and at 1280 px, one time with the script of the UI bundle blocked and one time with the script
- **THEN** the menu bar has the same height in the two views, and only the view with the script holds the search field

### Requirement: The navigation of the Vue site starts with the home page

The default navigation of a site that `devops docs site build --renderer vue` builds SHALL have the home page as its first entry, and SHALL mark the entry of the open page with `aria-current="page"`. A site with one page SHALL have no search field. A site with one page and no external navigation link SHALL also have no navigation. A site with one page and an external navigation link, such as the Project review, SHALL keep the navigation, so that the link stays on the page.

#### Scenario: The home page is the first entry

- **WHEN** `build_vue_docs_site()` runs on a repository with no `.nav.yml` that holds `README.md`, `CHANGELOG.md`, `CONTEXT.md` and `docs/guide.md`
- **THEN** the navigation of the home page lists `./`, `CHANGELOG/`, `CONTEXT/` and `docs/guide/` in that order, and only the entry `./` has `aria-current="page"`

#### Scenario: A site with one page has no navigation

- **WHEN** `build_vue_docs_site()` runs on a repository whose only document is `README.md`
- **THEN** `index.html` holds no element `docs-site__nav` and no element `devops-docs-search`, and holds the menu bar and the theme switch

#### Scenario: A site with one page and a Project review link keeps the link

- **WHEN** `build_vue_docs_site()` runs with a Project review URL on a repository whose only document is `README.md`
- **THEN** `index.html` holds the navigation with the link to the Project review, and holds no element `devops-docs-search`

### Requirement: The title of a page of the Vue site holds its first heading

The `<title>` of each page that `devops docs site build --renderer vue` builds SHALL be the first heading of the page, a dash and the title of the site. When the first heading is the title of the site, or starts or ends with it as a word, the `<title>` SHALL be the first heading only.

#### Scenario: The title starts with the heading of the page

- **WHEN** `build_vue_docs_site()` runs with the site title `demo` on a page that starts with `# Install guide`
- **THEN** the title is `Install guide — demo`

#### Scenario: The heading already names the site

- **WHEN** `build_vue_docs_site()` runs with the site title `demo` on a page that starts with `# demo`, `# demo — a small tool` or `# Architecture — demo`
- **THEN** the title is the text of that heading

#### Scenario: The heading holds a longer word

- **WHEN** `build_vue_docs_site()` runs with the site title `demo` on a page that starts with `# demonstration`
- **THEN** the title is `demonstration — demo`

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

### Requirement: The strict Vue site build fails on a raw HTML tag

`devops docs site build --renderer vue --strict` SHALL fail when a published page holds a raw HTML tag, and the failure SHALL name the page and the line of the tag. The Vue renderer reads raw HTML with the HTML rules of its parser, emits no text for an HTML comment, and shows each other raw HTML tag as text. A picture pair in the form of rule D3 of `docs/DESIGN.md` is no raw HTML tag.

#### Scenario: A div block in a page of docs

- **WHEN** a page of `docs/` holds a `<div>` block and `devops docs site build --renderer vue --strict`
  runs
- **THEN** the command exits non-zero and prints the page path and the line of the `<div>` tag

### Requirement: The Vue site build warns on a raw HTML tag without strict mode

Without `--strict`, `devops docs site build --renderer vue` SHALL build the site and print one warning for each raw HTML tag of a published page. Each warning SHALL name the page and the line of the tag.

#### Scenario: Two div blocks in a page of docs

- **WHEN** a page of `docs/` holds two `<div>` blocks and `devops docs site build --renderer vue` runs
- **THEN** the command exits 0, builds the site, and prints two warnings, each naming the page and the line of its block

### Requirement: A raw HTML tag inside code is no finding

The raw HTML check of the Vue site build SHALL report no raw HTML tag for a tag inside a code span or a fenced code block.

#### Scenario: A div tag inside a fenced code block

- **WHEN** a page of `docs/` holds `<div>` inside a fenced code block and `devops docs site build --renderer vue --strict` runs
- **THEN** the command exits 0 and prints no raw HTML warning

#### Scenario: A div tag inside a code span

- **WHEN** a page of `docs/` holds a `<div>` tag inside backticks and `devops docs site build --renderer vue --strict` runs
- **THEN** the command exits 0 and prints no raw HTML warning

### Requirement: A page with no raw HTML tag passes the strict Vue build

`devops docs site build --renderer vue --strict` SHALL pass when no published page holds a raw HTML tag.

#### Scenario: Strict build with clean pages

- **WHEN** no published page holds a raw HTML tag and `devops docs site build --renderer vue --strict` runs
- **THEN** the command exits 0 and prints no raw HTML warning

### Requirement: The site-build docs state the rule for raw HTML tags

`docs/commands/docs.md` and `docs/SDLC.md` SHALL state that a page of `docs/` holds no raw HTML tag that the Vue renderer shows as text, that the picture pair of rule D3 is no such tag, and that `--renderer vue --strict` fails on one and names the page and the line.

#### Scenario: The site-build docs show the rule

- **WHEN** a reader reads the `--strict` row of `docs/commands/docs.md` and the docs site build section of `docs/SDLC.md`
- **THEN** both state that a page of `docs/` holds no raw HTML tag but the picture pair, and that `--renderer vue --strict` fails on one and names the page and the line

### Requirement: The head of each page of the Vue site describes the site for a shared link

Each page that `devops docs site build --renderer vue` builds SHALL hold `description`, `og:type`, `og:title`, `og:description`, `og:url` and `twitter:card` in its head. The text SHALL come from `site_url` and `site_description` of `zensical.toml`. For an absent description it SHALL come from the event of GitHub Actions, and for an absent address from GitHub Pages. Each value SHALL be escaped, and the head SHALL hold no tag for a value that is absent.

#### Scenario: The settings hold a description and an address

- **WHEN** `zensical.toml` holds `site_description` and `site_url = "https://example.com/demo"`, and the build makes the page of `docs/guide.md`
- **THEN** the head holds the description two times, the `og:url` `https://example.com/demo/docs/guide/` and the card `summary`, and holds no `og:image`

#### Scenario: The settings name an image

- **WHEN** `extra.og_image` holds the URL of an image
- **THEN** the head holds that URL as `og:image` and the card `summary_large_image`

#### Scenario: The repository has no site settings

- **WHEN** a repository with the origin `https://github.com/example/demo.git` holds no `zensical.toml`, and `GITHUB_EVENT_PATH` is not set
- **THEN** the head holds `og:type`, `og:title`, the `og:url` `https://example.github.io/demo/` and the card `summary`, and no other tag of this requirement

### Requirement: The Vue site takes an absent description from the event of GitHub Actions

When `zensical.toml` holds no `site_description`, the description of each page of the Vue site SHALL be `repository.description` of the JSON file that `GITHUB_EVENT_PATH` names.

#### Scenario: GitHub Actions gives the description of the repository

- **WHEN** the settings hold no `site_description`, and the file of `GITHUB_EVENT_PATH` holds a `repository.description`
- **THEN** the head holds that text as `description` and `og:description`

#### Scenario: The settings hold a description

- **WHEN** the settings hold a `site_description`, and the event file holds another text
- **THEN** the head holds the text of the settings

#### Scenario: The event holds no description

- **WHEN** the settings hold no `site_description`, and the event file holds a null description or no repository
- **THEN** the build passes and the head holds no description tag

### Requirement: The images of one paragraph of the Vue site stand in a row

The images of one paragraph of a page of the Vue site SHALL stand in a row that continues on the next line when the row is full. An image that is wider than the text SHALL have the width of the text.

#### Scenario: Two badges and a wide image

- **WHEN** Google Chrome opens a page with two badges in one paragraph and an image of 1600 px in another, at 400 px and at 1280 px
- **THEN** the second badge is at the right of the first badge, and the wide image has the width of its paragraph

### Requirement: The Vue site shows a GitHub alert as a callout

`devops docs site build --renderer vue` SHALL show a GitHub alert as a callout whose title is the name of the alert, and SHALL NOT show its marker. The site stylesheet SHALL take the colors and the sizes of the callout from the design tokens.

#### Scenario: A tip and a quotation

- **WHEN** a page holds the alert `> [!TIP]` with a text, and then a quotation
- **THEN** the page holds a callout with the title `Tip` and that text, and holds the quotation as a `blockquote`

### Requirement: The Zensical site serves Mermaid at a pinned version

`devops docs site build` SHALL copy the browser build of Mermaid that `web/docs-site/package-lock.json` pins into the site, and SHALL stop when an installed package does not have the sha512 of the lockfile. Each page with a diagram SHALL load that file before the script of the theme, and no other page SHALL load it. A repository with no lockfile in `web/docs-site/` SHALL get no file and SHALL need no npm.

#### Scenario: The stage installs the pinned library

- **WHEN** `stage_site` runs on a repository with `web/docs-site/package.json` and `web/docs-site/package-lock.json`
- **THEN** it runs `npm ci --ignore-scripts` on copies of the two files in the stage, and `docs/assets/js/mermaid.min.js` of the staged pages holds the installed file

#### Scenario: A package has another hash

- **WHEN** `npm ci` stops because the hash of a package is not that of the lockfile
- **THEN** the build stops with the output of npm and its exit code

### Requirement: The site check refuses a script of another host

`.github/scripts/docs_theme_check.py` SHALL refuse each request of a diagram page to a host other than the served site, and the requests of a layout view other than fonts and stylesheets. It SHALL fail when a page that it opens requests a script from another host, or when the HTML of any page holds a script element with such an address. The failure SHALL name the address.

#### Scenario: A page loads a script from a CDN

- **WHEN** the check opens a page that loads a script from another host
- **THEN** it exits 1 and prints the address of the script

### Requirement: The site build has a dry run

`devops docs site build --dry-run` SHALL print the plan of the build with the npm command that sends requests, and SHALL start no program and write no file.

#### Scenario: A dry run of a site with pinned libraries

- **WHEN** `devops docs site build --dry-run` runs on a repository with `web/docs-site/`
- **THEN** it exits 0, and `requests` of the plan holds the `npm ci` command

### Requirement: The Vue site serves Mermaid to the pages with a diagram

`devops docs site build --renderer vue` SHALL install the pins of `web/docs-site/` with the install step of the Zensical stage and SHALL put the browser build of Mermaid at `/docs/assets/js/mermaid.min.js` below the root of the site. Only a page with a Mermaid fence SHALL load it, after the UI bundle. A failed install SHALL stop the build. A repository with no lockfile in `web/docs-site/` SHALL get no file, SHALL need no npm, and its pages SHALL show the source of the diagram.

#### Scenario: Two of three pages hold a diagram

- **WHEN** `build_vue_docs_site()` runs on a repository with the npm pins and three pages, of which two hold a Mermaid fence
- **THEN** the site holds the installed file, the two pages load the UI bundle and then the file, the third page loads only the UI bundle, and each fence is a code block with the class `language-mermaid`

#### Scenario: The repository pins no library

- **WHEN** `build_vue_docs_site()` runs on the same pages with no `web/docs-site/package-lock.json`
- **THEN** the build starts no npm, and each page loads only the UI bundle

#### Scenario: A package has another hash

- **WHEN** `npm ci` stops because the hash of a package is not that of the lockfile
- **THEN** the build stops with the output of npm

### Requirement: The UI bundle draws each Mermaid fence of a docs page

The UI bundle SHALL draw each Mermaid fence of a page that loads the library, with the Mermaid theme `base`, the colors of the token CSS variables and `securityLevel` `strict`. It SHALL draw each diagram again when the theme changes between light and dark. A diagram that Mermaid cannot read SHALL stay a code block, and the other diagrams SHALL be drawn.

#### Scenario: A page with two good diagrams and a broken one

- **WHEN** Google Chrome opens the page at 400 px and at 1280 px in the light and the dark color scheme
- **THEN** the two good diagrams have the value of `--color-surface` as their fill, the broken one is a visible code block, and the console holds one error that names diagram 2

#### Scenario: The reader changes the theme

- **WHEN** the reader selects `Light` and then `Dark` on a page that shows its diagrams in the light theme
- **THEN** the bundle draws the diagrams one more time, with the dark value of `--color-surface`

### Requirement: A diagram of the Vue site keeps its size and its source

A drawn diagram SHALL keep its own width in a box that scrolls to the side, and the page SHALL NOT scroll to the side. The box SHALL take keyboard focus and SHALL have the role `region` and a name that holds `Diagram`, its number on the page and the nearest heading before it. The source of the diagram SHALL be in a closed `details` element after the box. With no script, the page SHALL show the source.

#### Scenario: A diagram that is wider than the window

- **WHEN** Google Chrome opens a page with a diagram of 900 px at 400 px
- **THEN** the diagram is 900 px wide, its box scrolls, the page does not, and `Source of diagram 1` holds the code block

#### Scenario: Scripts are off

- **WHEN** Google Chrome opens the page with scripts off
- **THEN** each Mermaid code block is visible

#### Scenario: Two diagrams of one page

- **WHEN** a page holds its first diagram under the heading `Diagrams` and its third diagram under the heading `The second part`
- **THEN** the boxes have the names `Diagram 1: Diagrams` and `Diagram 3: The second part`

### Requirement: The site check fails for a diagram of the Vue site that is not drawn

`.github/scripts/docs_theme_check.py --vue` SHALL open each page of a built Vue site that holds a Mermaid fence, in the light scheme and after a change to the dark scheme, and SHALL refuse each request to another host. It SHALL exit 1 when a fence is not drawn, when a node does not have the value of `--color-surface`, or when the site holds no Mermaid fence. The job Docs Site Build SHALL run it on the site that it builds with the Vue renderer.

#### Scenario: The site draws its diagrams

- **WHEN** the check runs on a site whose bundle draws each fence
- **THEN** it exits 0

#### Scenario: A page shows the source of a diagram

- **WHEN** the check runs on a site whose pages do not load the library
- **THEN** it exits 1 and names the page and the number of code blocks that remained

### Requirement: Vue heading ids match GitHub

The Vue docs site builder SHALL give each heading the id of `github-slugger` 2.0.0: lower case, then remove each character of the Unicode categories `No`, `Pd` except `-`, `Pe`, `Pf`, `Pi`, `Po`, `Ps`, `S*`, `Cc`, `Cf`, `Cn`, `Co` and `Z*` except the space, then replace each space with one hyphen. It SHALL keep each combining mark and `_`, trim no text, give `section` to a heading with no character left, and each id SHALL equal the id in the GitHub id table of the test.

#### Scenario: Heading with an ampersand

- **WHEN** the Vue renderer builds a page with the heading `Zero-trust security & egress safety principles`
- **THEN** the heading id is `zero-trust-security--egress-safety-principles`

#### Scenario: Heading that starts with a hyphen

- **WHEN** the Vue renderer builds a page with the heading `--strict`
- **THEN** the heading id is `--strict`

#### Scenario: Heading with an emoji and a variation selector

- **WHEN** the strict Vue build runs on a repository whose `README.md` holds the heading `## ⚙️ Installation` and the link `[i](#%EF%B8%8F-installation)`
- **THEN** the build exits 0, the heading id is `\ufe0f-installation`, and the accepted link holds the same fragment

#### Scenario: Heading that ends with an image

- **WHEN** the strict Vue build runs on a repository whose `README.md` holds the heading `## Lib ![b](https://example.com/b.svg)` and the link `[i](#lib-)`, and a second page holds the heading `## Lib`
- **THEN** the build exits 0, the first heading id is `lib-`, and the id of the heading `## Lib` is `lib`

#### Scenario: Heading in Devanagari

- **WHEN** the Vue renderer builds a page with the heading `## हिन्दी`
- **THEN** the heading id is `हिन्दी`, and it holds the same combining marks as the heading text

### Requirement: Strict Vue build rejects an absent heading anchor

`devops docs site build --renderer vue --strict` SHALL fail when a relative link to a published page names an anchor that the target page does not have, and the failure SHALL name the source file and the link. Without `--strict`, the build SHALL print one warning for each such link and build the site. The check SHALL compare the anchor of the address that the Markdown parser gives the link.

#### Scenario: Missing heading anchor with strict

- **WHEN** a published document links to a heading anchor that the target published page does not have and `devops docs site build --renderer vue --strict` runs
- **THEN** the command exits non-zero and its output names the source file and the link

#### Scenario: Missing heading anchor without strict

- **WHEN** a published document links to a heading anchor that the target published page does not have and `devops docs site build --renderer vue` runs without `--strict`
- **THEN** the command exits 0, prints a warning that names the source file and the link, and builds the site

#### Scenario: Escaped underscore in a heading link

- **WHEN** the strict Vue build runs on a repository whose published page `docs/start.md` holds `[i](guide.md#my\_heading)` and whose published page `docs/guide.md` holds the heading `## My_heading`
- **THEN** the build exits 0 and reports no missing heading anchor

### Requirement: Present published documents pass the strict Vue build

`devops docs site build --renderer vue --strict` SHALL pass for the published documents of devops-cli.

#### Scenario: Current repository documents

- **WHEN** `devops docs site build --renderer vue --strict` runs against the repository documents
- **THEN** the command exits 0 and reports no missing heading anchor

### Requirement: A commit refuses a flowchart above the size limits

Three hooks SHALL read each Mermaid block that starts with `flowchart`, with its fence in the first column, in Markdown files of the root and `docs/`. `pygrep-mermaid-box-name` SHALL fail for a name of more than 28 characters, `pygrep-mermaid-box-count` for more than 15 boxes, and `pygrep-mermaid-group-count` for more than 6 groups. A box is an id before `[`, `(` or `{`, at the start of a line or after `>`, `---` or `&` and an optional edge label. They SHALL run at a commit and in `make lint`.

#### Scenario: A box name of 29 characters

- **WHEN** `uv run pre-commit run pygrep-mermaid-box-name --files docs/<page>.md` runs on a page with a flowchart that has a box name of 29 characters
- **THEN** the command exits 1, and the last line that the hook prints holds the name

#### Scenario: A box name of 28 characters

- **WHEN** the same command runs on a page whose longest box name has 28 characters and whose group name has 34
- **THEN** the command exits 0

#### Scenario: One box or one group too many

- **WHEN** `pygrep-mermaid-box-count` runs on a page with a flowchart of 16 boxes, or `pygrep-mermaid-group-count` on one of 7 groups
- **THEN** the hook exits 1, and it exits 0 for 15 boxes and for 6 groups

#### Scenario: Text that looks like a box

- **WHEN** `pygrep-mermaid-box-count` runs on a page with a flowchart of 15 boxes, a group with a title after them, and labels such as `-->|"run(cmd)"|` and `-- run(cmd) -->`
- **THEN** the hook exits 0

#### Scenario: A box name with a character outside ASCII

- **WHEN** `pygrep-mermaid-box-name` reads a box name with a character outside ASCII
- **THEN** the character counts as its UTF-8 bytes, so a name of 27 characters with one `ß` is the longest that passes

### Requirement: An HTML comment gives no text on a page of the Vue site

`devops docs site build --renderer vue` SHALL emit no text for an HTML comment of a published page, in
a comment block and in an inline comment of a line. The page HTML and the search index SHALL hold no
text of the comment, and the strict build SHALL report no defect for it.

#### Scenario: A page holds a comment block with an empty line and an inline comment

- **WHEN** a page of `docs/` holds `<!-- GENERATED_INDEX_START -->` on its own line, a comment of three
  lines with an empty line and a picture in it, and an inline comment between two words of a line, and
  `build_vue_docs_site()` runs with `strict=True`
- **THEN** the page HTML holds the two words of the line and no text of either comment and no picture
  of the comment, and `search-index.json` holds no text of either comment

### Requirement: A comment inside code stays on the page of the Vue site

The Vue renderer SHALL show a comment that a page holds in a code span or in a code block as the text
of the code.

#### Scenario: Comment syntax in a code span and in a fenced code block

- **WHEN** a page of `docs/` holds `<!-- keep -->` in a code span and in a fenced code block, and
  `build_vue_docs_site()` runs
- **THEN** the page HTML holds `&lt;!-- keep --&gt;` in a `<code>` element of the code span and in the
  `<code>` element of the code block

### Requirement: A raw HTML tag of a page of the Vue site stays text without strict mode

Without `--strict`, the Vue renderer SHALL show each raw HTML tag that is no comment as escaped text,
so no raw HTML of a page becomes an element of the site.

#### Scenario: A script block in a non-strict build

- **WHEN** a page of `docs/` holds a `<script>` block with the text `alert(1)` and
  `build_vue_docs_site()` runs with `strict=False`
- **THEN** the page HTML holds the escaped text of that block and no `<script>` element of that page

### Requirement: The home page of a repository with no home document renders the first page from the site root

When a repository holds no `README.md` and no `index.md`, the Vue site build SHALL write `index.html`
from the first page rendered with the empty page key, so each relative address of that page resolves
from the root of the site.

#### Scenario: The first page links to another page

- **WHEN** a temporary repository holds `docs/guide/a.md`, which links to `b.md`, and `docs/guide/b.md`,
  and `build_vue_docs_site()` runs
- **THEN** the address of that link in `index.html` resolves from the root of the site to the page
  `docs/guide/b/`, and no address of the article leaves the root of the site

#### Scenario: The first page shows a relative picture

- **WHEN** a temporary repository holds `docs/guide/a.md`, which shows `pic.png` as a picture, and the
  picture at `docs/guide/pic.png`, and the build has no address of the repository, and
  `build_vue_docs_site()` runs
- **THEN** the `src` of that picture in `index.html` resolves from the root of the site to
  `docs/guide/pic.png`, and the `src` of the same picture in the page `docs/guide/a/` resolves to that
  same file

### Requirement: The Vue site shows a picture pair in the theme of the page

The Vue renderer SHALL read the `<picture>` block of rule D3 of `docs/DESIGN.md` in one form: a block of four lines before an empty line or the page end, with a dark source and an image with `src`, `width`, `height` and `alt`. Each path SHALL be a relative path of a PNG, WebP, AVIF or JPEG file in `docs/`, not in `docs/agent/`. The site SHALL hold both files, and the page SHALL show the picture of its theme with no script. Another form SHALL stay raw HTML. No raw HTML SHALL go to the site.

#### Scenario: A home page and a page of docs hold the block

- **WHEN** `build_vue_docs_site()` runs with `strict` on a repository whose `README.md` and `docs/guide/page.md` hold the block with the two files of `docs/assets/`
- **THEN** the build passes, each page holds two images whose addresses start at the page, the site holds the two files, and the text of `alt` is escaped

#### Scenario: A block of another form

- **WHEN** a block has one more attribute or tag, no `alt` text, an address of another host, a root path, a path out of `docs/`, a path in `docs/agent/`, or a file that is absent or no image
- **THEN** the build with `strict` stops and names the page and the line, and the build without `strict` shows the block as text and copies no file

#### Scenario: The reader changes the theme

- **WHEN** Google Chrome opens the page in the light or the dark color scheme, and the reader selects the other theme and then `System` with the theme switch
- **THEN** the page shows the picture of the color scheme, then the picture of the other theme, and then the first one, and the browser loads the second picture only after the first change

### Requirement: The Vue site has a 404 page that works at each depth

`devops docs site build --renderer vue` SHALL write `404.html` in the root of the site, with the page frame, a drawing and a button to the home page. Each link and each file address of the page SHALL start at the root path of the site. The root path SHALL come from `site_url` of `zensical.toml`, or from the address that GitHub Pages gives the repository when `site_url` is absent. It SHALL be `/` for a repository of another host.

#### Scenario: The address of the site has a path

- **WHEN** `zensical.toml` holds `site_url = "https://docs.example.com/tools/demo"`
- **THEN** each link and each file address of `404.html` that is not of another host starts with `/tools/demo/`

#### Scenario: The repository has no site address

- **WHEN** a repository with the origin `https://github.com/Example/demo.git` holds no `site_url`
- **THEN** each link and each file address of `404.html` that is not of another host starts with `/demo/`, and with `/` for the repository `example.github.io`

#### Scenario: Google Chrome opens a missing address at two depths

- **WHEN** the server gives `404.html` for the address `none` and for the address `docs/guide/none/` of the site
- **THEN** the page has the colors of its theme, each file of the page loads, and the button opens the home page

### Requirement: Each page of the Vue site has a link to report a mistake

The footer of each page of the Vue site SHALL have the link `Report a mistake`. It SHALL open a new issue of the repository with the absolute address of the page: in the first text area with an `id` of `.github/ISSUE_TEMPLATE/bug_report.yml`, or in the body when there is no such field. The 404 page SHALL have no such link, because its address is a text of the reader. A site with no repository address or no site address SHALL have no such link.

#### Scenario: A page with a character that ends a query parameter

- **WHEN** `site_url` is `https://example.com/demo/`, and the build makes the page of `docs/a & b.md` in a repository on GitHub
- **THEN** the link of the page goes to `issues/new` of the repository, and its parameter `body` is `Page: https://example.com/demo/docs/a%20%26%20b/`

#### Scenario: A repository with a bug form

- **WHEN** the first text area of `.github/ISSUE_TEMPLATE/bug_report.yml` has the `id` `description`
- **THEN** the link has the parameter `template` with the value `bug_report.yml`, and the parameter `description` holds the address of the page

#### Scenario: A repository with no remote

- **WHEN** the repository has no remote and `zensical.toml` holds no `repo_url`
- **THEN** no page holds a link to report a mistake

### Requirement: The instructions for agents are no pages of a docs site

`devops docs site build` SHALL leave out each file with the name `AGENTS.md`, `CLAUDE.md` or `GEMINI.md`, at the root and in `docs/`, with the two renderers and with no setting. A link to such a file SHALL go to the file on GitHub at the build commit, and the strict build SHALL pass when `.nav.yml` lists one with the Vue renderer.

#### Scenario: The Vue site

- **WHEN** `build_vue_docs_site()` runs with `strict` on a repository that holds the three files and `docs/guide/AGENTS.md`, whose `.nav.yml` lists `AGENTS.md`, and whose guide links to two of the files
- **THEN** the site has no page, no navigation entry and no search entry for them, and the two links go to GitHub

#### Scenario: The Zensical stage

- **WHEN** `stage_site()` runs on a repository that holds the same files
- **THEN** the staged pages hold none of them, and the two links go to GitHub

### Requirement: The link preview of the Vue site shows a picture

The head of each page of the Vue site SHALL hold the absolute address of one image as `og:image` when the site has one. The image SHALL be `extra.og_image` of `zensical.toml`, or the light picture of the first picture pair of the home page, with its text as `og:image:alt`. A site with neither SHALL have no `og:image`.

#### Scenario: The home page holds a picture pair

- **WHEN** `README.md` and `docs/guide.md` each hold a picture pair, and `extra.og_image` is absent
- **THEN** the head of the two pages holds the absolute address of the light picture of `README.md` as `og:image`, its text as `og:image:alt` and the card `summary_large_image`

#### Scenario: The settings name another image

- **WHEN** `README.md` holds a picture pair and `extra.og_image` is `https://example.com/a.png`
- **THEN** the head of each page holds `https://example.com/a.png` as `og:image` and no `og:image:alt`

### Requirement: A long paragraph gives each image a raw GitHub address
When the Zensical stage rewrites a relative image destination in a paragraph of nine or more images, the stage SHALL give each such image a `/raw/` address at the build commit and SHALL NOT give it a `/blob/` address.

#### Scenario: Paragraphs with nine, twelve and twenty images
- **WHEN** `stage_site()` runs on a repository whose home page holds separate paragraphs of 9, 12 and 20 relative images that point to files outside the site
- **THEN** each image destination in the staged files is a GitHub `/raw/` address at the build commit

### Requirement: An escaped exclamation mark before a link keeps the link
When a relative link destination follows an escaped exclamation mark, the Zensical stage SHALL give it a `/blob/` address at the build commit and SHALL NOT give it a `/raw/` address.

#### Scenario: Escaped exclamation before a link
- **WHEN** `stage_site()` runs on a repository whose home page holds `\![terms](src/terms.md)` and the file exists outside the site
- **THEN** the staged page holds a GitHub `/blob/` address for `src/terms.md`

### Requirement: The raw HTML check reports a tag after an HTML comment

The raw HTML check of the Vue site build SHALL report a raw HTML tag that follows an HTML comment in the same HTML block, and the finding SHALL name the line of the tag. An HTML comment SHALL give no finding, also when its text holds a tag.

#### Scenario: A comment and a tag on one line

- **WHEN** a page of `docs/` holds the line `<!-- note --> <b>bold</b>` and `devops docs site build --renderer vue --strict` runs
- **THEN** the command exits non-zero and prints the page path and the line of the `<b>` tag

#### Scenario: A line with only an HTML comment

- **WHEN** a page of `docs/` holds the line `<!-- note -->` and `devops docs site build --renderer vue --strict` runs
- **THEN** the command exits 0 and prints no raw HTML warning for that line

### Requirement: The Vue site build escapes each rewritten link address

The Vue site build SHALL write the address of each link that it rewrites to a page of the site into the `href` attribute through the `markdown-it` renderer, so that the renderer escapes the attribute, and SHALL NOT add an attribute to the link from the text of the page address. The path SHALL be a percent-encoded URL path, keeping `/`, and the fragment SHALL stay as the source writes it.

#### Scenario: A document name with a quote character

- **WHEN** the Vue site build runs on a repository whose `README.md` holds `[x](docs/x%22%20onclick=%22alert%281%29.md)` and whose published file `docs/x" onclick="alert(1).md` holds a paragraph
- **THEN** the built home page holds one `href` attribute on that link with the escaped page address `docs/x%22%20onclick%3D%22alert%281%29/`, and the link has no `onclick` attribute

#### Scenario: A link to another published page keeps its address and its anchor

- **WHEN** `README.md` holds `[x](docs/guide.md#install)` and the site publishes `docs/guide.md`
- **THEN** the built home page holds `href="docs/guide/#install"`

#### Scenario: A link to a published folder that holds a hash

- **WHEN** the Vue site build runs on a repository whose `README.md` holds `[x](docs/c%23/)` and whose published page `docs/c#/README.md` holds a paragraph
- **THEN** the built home page holds `href="docs/c%23/"`

#### Scenario: A link to a file under a published folder that holds a hash

- **WHEN** the Vue site build runs on a repository whose published page `docs/start.md` holds `[y](c%23/README.md)` and whose published page `docs/c#/README.md` holds a paragraph
- **THEN** the built page of `docs/start.md` holds `href="../../docs/c%23/"`

### Requirement: The Vue site build reports a link with an invalid host
When `urlsplit` rejects the host of a link destination, the Vue site build SHALL keep the link as it is, SHALL NOT stop with a `ValueError`, and SHALL record one finding that names the page and the link.

#### Scenario: A malformed IPv6 host in a page of the Vue site
- **WHEN** the Vue site build runs on a repository whose `README.md` holds `[x](http://[foo:bar]/x.md)`
- **THEN** the build completes, the built home page keeps `http://[foo:bar]/x.md` as the link address, and `SiteDefects.malformed_links` of the report holds one finding with the page `README.md` and the link `http://[foo:bar]/x.md`

#### Scenario: A malformed host between angle brackets in a page of the Vue site
- **WHEN** the Vue site build runs on a repository whose `README.md` holds the link `<http://[foo:bar]/x.md>`
- **THEN** `SiteDefects.malformed_links` of the report holds one finding with the page `README.md` and the link `http://[foo:bar]/x.md`

#### Scenario: One page names the same malformed link twice
- **WHEN** `README.md` holds the link `[x](http://[foo:bar]/x.md)` in two paragraphs
- **THEN** `SiteDefects.malformed_links` holds one finding for that page and that link

### Requirement: The Zensical stage reports a link with an invalid host
When `urlsplit` rejects the host of a link destination, the Zensical stage SHALL keep the link as it is, SHALL NOT stop with a `ValueError`, and SHALL record one finding that names the page and the link.

#### Scenario: A malformed IPv6 host in a page of the Zensical stage
- **WHEN** `stage_site()` runs on a repository whose `README.md` holds `[x](http://[foo:bar]/x.md)`
- **THEN** the stage completes, the staged `README.md` keeps `http://[foo:bar]/x.md` as the link destination, and `StagedSite.malformed_links` holds one finding with the page `README.md` and the link `http://[foo:bar]/x.md`

#### Scenario: A malformed host between angle brackets in the Zensical stage
- **WHEN** `stage_site()` runs on a repository whose `README.md` holds the link `<http://[foo:bar]/x.md>`
- **THEN** `StagedSite.malformed_links` holds one finding with the page `README.md` and the link `http://[foo:bar]/x.md`

#### Scenario: The site build reports the finding of the stage
- **WHEN** `build_site()` runs on a repository whose `README.md` holds `[x](http://[foo:bar]/x.md)`
- **THEN** `SiteDefects.malformed_links` of the report holds the finding that the stage recorded

### Requirement: Both renderers keep a link with an invalid host unchanged
The Vue build and the Zensical stage SHALL reach the same decision for a link destination whose host `urlsplit` rejects: they SHALL keep the link as it is and SHALL record the same page and the same link.

#### Scenario: The two renderers receive the same malformed link
- **WHEN** a repository whose `README.md` holds `[x](http://[foo:bar]/x.md)` goes through the Vue site build and through `stage_site()`
- **THEN** both keep the link as it is, both record the page `README.md` and the link `http://[foo:bar]/x.md`, and neither raises a `ValueError`

### Requirement: The outside-nav warning names the page path as it stands

Without `--strict`, `devops docs site build` SHALL print the warning for a built page that no nav link lists with the URL path of that page exactly as the built site holds it, a pair of square brackets included.

#### Scenario: A built page outside the nav with a bracket pair

- **WHEN** a built page has the URL path `docs/[draft] guide/`, no nav link lists it, and `devops docs site build` runs without `--strict`
- **THEN** the command exits 0 and its output holds `docs/[draft] guide/`

### Requirement: The missing-build-commit warning names the page path as it stands

Without `--strict`, `devops docs site build` SHALL print the warning for a built page whose build commit is not the commit of the build with the URL path of that page exactly as the built site holds it, a pair of square brackets included.

#### Scenario: A built page without the build commit with a bracket pair

- **WHEN** a built page has the URL path `docs/[draft] guide/`, its build commit is not the commit of the build, and `devops docs site build` runs without `--strict`
- **THEN** the command exits 0 and its output holds `docs/[draft] guide/`

### Requirement: The raw-HTML warning names the page as it stands

Without `--strict`, `devops docs site build --renderer vue` SHALL print the warning for each raw HTML tag of a published page with the path of that page exactly as the repository holds it, a pair of square brackets included.

#### Scenario: A page with a raw HTML tag and a bracket pair in its name

- **WHEN** the page `docs/[draft] guide.md` holds `<kbd>` at line 3 and `devops docs site build --renderer vue` runs without `--strict`
- **THEN** the command exits 0 and each warning of the raw HTML tags holds `docs/[draft] guide.md`

### Requirement: The missing-anchor warning names the page and the link as they stand

Without `--strict`, `devops docs site build --renderer vue` SHALL print the warning for each link to an absent heading anchor with the path of the source page and the link exactly as the repository holds them, a pair of square brackets included.

#### Scenario: A page with a missing-anchor link and a bracket pair in its name

- **WHEN** the page `docs/[draft] guide.md` holds the link `guide/page.md#[no]` at line 7 to an anchor that the target page does not have, and `devops docs site build --renderer vue` runs without `--strict`
- **THEN** the command exits 0 and the warning holds `docs/[draft] guide.md` and `guide/page.md#[no]`

### Requirement: Each form of a GitHub remote gives the address of the repository

The Vue site build SHALL take the repository address from `repo_url` of `zensical.toml` or, when that is absent, from the `origin` remote. It SHALL give `https://github.com/<owner>/<repository>` for the three GitHub forms of a remote: the scp form, the `ssh` URL form that names the user `git` on the host `github.com`, and the `https` URL form. The head, the link to report a mistake and each link of a page to the repository SHALL use that address.

#### Scenario: The ssh URL form of a GitHub remote

- **WHEN** `zensical.toml` holds no `repo_url` and no `site_url`, the `origin` remote is the `ssh` URL of the user `git` on the host `github.com` with the path `example/demo.git`, and `devops docs site build --renderer vue` builds the site
- **THEN** `index.html` holds the `og:url` `https://example.github.io/demo/`, each page holds the link `Report a mistake` to `issues/new` of `https://github.com/example/demo`, and the link to the repository on each page is `https://github.com/example/demo` with no link of the scheme `ssh`

#### Scenario: The three GitHub forms of one repository

- **WHEN** the build runs on repositories whose `origin` remote is the scp form of `example/demo`, the `ssh` URL form of `example/demo` with the user `git` on the host `github.com`, and the `https` URL form of `example/demo`
- **THEN** the three sites hold the same `og:url`, the same link to report a mistake and the same link to the repository

### Requirement: A remote of another host gives no GitHub Pages address

The Vue site build SHALL give no address of GitHub Pages and no link to report a mistake when `zensical.toml` holds no `site_url` and the `origin` remote is of a host that is not `github.com`.

#### Scenario: The origin remote of another host

- **WHEN** `zensical.toml` holds no `repo_url` and no `site_url`, the `origin` remote is `https://gitlab.example.com/example/demo`, and `devops docs site build --renderer vue` builds the site
- **THEN** no page holds `og:url` and no page holds the link `Report a mistake`

### Requirement: The Vue site shows no text of YAML front matter

`devops docs site build --renderer vue` SHALL emit no text, no heading and no horizontal line for a
YAML front matter block at the start of a published page, so the page starts with the title of the
document. The page HTML and `search-index.json` SHALL hold no key and no value of the front matter.
The site SHALL keep a horizontal line that a document with no front matter holds between two
paragraphs.

#### Scenario: A page of a document with front matter

- **WHEN** a published page holds a front matter block of three lines, an empty line and a level-1
  title, and `build_vue_docs_site()` runs
- **THEN** the article HTML of the page opens with the `<h1>` element of that title and holds no
  `<hr` element and no heading above it

#### Scenario: A search entry of a document with front matter

- **WHEN** a published page holds a front matter block with the key `status` and the value
  `superseded` above a body word, and `build_vue_docs_site()` runs
- **THEN** the excerpt of that page in `search-index.json` holds the body word and holds neither
  `status` nor `superseded`

#### Scenario: A horizontal line of a document with no front matter

- **WHEN** a published page with no front matter holds two paragraphs with `---` between them, and
  `build_vue_docs_site()` runs
- **THEN** the article HTML of the page holds an `<hr` element between the two paragraphs

### Requirement: The raw HTML check reads no tag of the front matter and keeps each source line

The raw HTML check of the Vue site build SHALL report no finding for a raw HTML tag that a YAML front
matter block holds, and SHALL report a raw HTML tag after the front matter at its line in the source
file.

#### Scenario: A raw HTML tag before and after the front matter

- **WHEN** a published page holds a front matter block of lines 1 to 3 with a `<b>` tag in a value,
  an empty line 4 and a `<b>` tag on line 5, and `build_vue_docs_site()` runs
- **THEN** the defects of the build hold two raw HTML findings for that page, at line 5 with the tags
  `<b>` and `</b>`, and no finding of line 2
