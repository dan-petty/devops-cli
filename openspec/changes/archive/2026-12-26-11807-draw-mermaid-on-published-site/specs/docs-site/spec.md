## ADDED Requirements

### Requirement: The Vue site serves Mermaid to the pages with a diagram

`devops docs site build --renderer vue` SHALL install the pins of `web/docs-site/` with the install step of the Zensical stage and SHALL put the browser build of Mermaid at `docs/assets/js/mermaid.min.js` of the site. Only a page with a Mermaid fence SHALL load it, after the UI bundle. A failed install SHALL stop the build. A repository with no lockfile in `web/docs-site/` SHALL get no file, SHALL need no npm, and its pages SHALL show the source of the diagram.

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

A drawn diagram SHALL keep its own width in a box that scrolls to the side, and the page SHALL NOT scroll to the side. The box SHALL take keyboard focus and SHALL have the role `region` and the name `Diagram` with its number on the page. The source of the diagram SHALL be in a closed `details` element after the box. With no script, the page SHALL show the source.

#### Scenario: A diagram that is wider than the window

- **WHEN** Google Chrome opens a page with a diagram of 900 px at 400 px
- **THEN** the diagram is 900 px wide, its box scrolls, the page does not, and `Source of diagram 1` holds the code block

#### Scenario: Scripts are off

- **WHEN** Google Chrome opens the page with scripts off
- **THEN** each Mermaid code block is visible

### Requirement: The site check fails for a diagram of the Vue site that is not drawn

`.github/scripts/docs_theme_check.py --vue` SHALL open each page of a built Vue site that holds a Mermaid fence, in the light scheme and after a change to the dark scheme, and SHALL refuse each request to another host. It SHALL exit 1 when a fence is not drawn, when a node does not have the value of `--color-surface`, or when the site holds no Mermaid fence. The job Docs Site Build SHALL run it on the site that it builds with the Vue renderer.

#### Scenario: The site draws its diagrams

- **WHEN** the check runs on a site whose bundle draws each fence
- **THEN** it exits 0

#### Scenario: A page shows the source of a diagram

- **WHEN** the check runs on a site whose pages do not load the library
- **THEN** it exits 1 and names the page and the number of code blocks that remained
