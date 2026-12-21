# Spec Delta

## MODIFIED Requirements

### Requirement: Vue, Hummingbird, and OpenUI GitHub Pages site builder
`devops docs site build --renderer vue` SHALL build a static GitHub Pages site for any repository with or without `zensical.toml` or `.nav.yml`. The site SHALL hold the shared UI bundle (`assets/ui/devops-ui.css`, `assets/ui/devops-ui.iife.js`), the design stylesheet `assets/design/site.css`, `search-index.json`, `.nojekyll` and `devops-build-commit` meta tags. A page SHALL load only the Google Fonts stylesheet from another host.

#### Scenario: Minimal repository builds a complete Vue and Hummingbird Pages site
- **WHEN** `build_vue_docs_site()` runs on a repository containing `README.md` and `docs/guide.md` with no `zensical.toml` and no `.nav.yml`.
- **THEN** The output directory holds `index.html`, `docs/guide/index.html`, `search-index.json`, `.nojekyll`, and `assets/ui/devops-ui.{css,iife.js}`, holds zero `.md` files, loads no stylesheet and no script from another host but the Google Fonts stylesheet, rewrites relative `.md` links and non-published repo file links, and passes `--strict` validation.

## ADDED Requirements

### Requirement: Each page of the Vue site has the phosphor page frame

Each page that `devops docs site build --renderer vue` builds SHALL have the menu bar, the section rule and the 88x31 button of the phosphor layer, and SHALL load `assets/design/site.css` after the stylesheet of the UI bundle. `assets/design/site.css` SHALL hold the text of `devops_cli.design.docs_site_css()`. Each code block SHALL be a screen panel, and each table SHALL be in a scroll box.

#### Scenario: A page holds the frame and the design stylesheet

- **WHEN** `build_vue_docs_site()` runs on a repository with the origin `https://github.com/example/frame-demo.git` that holds `README.md`, two other root documents and `docs/guide.md`
- **THEN** each page loads the Google Fonts link, `assets/ui/devops-ui.css` and `assets/design/site.css` in that order, holds a `phosphor-menu` with the brand `frame-demo` and a link `[G]itHub` to the repository, holds a section rule with the kicker `$ cat` and the path of its document, and holds no class `docs-shell`, `docs-grid`, `docs-sidebar`, `docs-prose` or `btn-outline`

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

- **WHEN** `build_vue_docs_site()` runs on a repository with no `.nav.yml` that holds `README.md`, `AGENTS.md`, `CHANGELOG.md` and `docs/guide.md`
- **THEN** the navigation of the home page lists `./`, `AGENTS/`, `CHANGELOG/` and `docs/guide/` in that order, and only the entry `./` has `aria-current="page"`

#### Scenario: A site with one page has no navigation

- **WHEN** `build_vue_docs_site()` runs on a repository whose only document is `README.md`
- **THEN** `index.html` holds no element `docs-site__nav` and no element `devops-docs-search`, and holds the menu bar and the theme switch

#### Scenario: A site with one page and a Project review link keeps the link

- **WHEN** `build_vue_docs_site()` runs with a Project review URL on a repository whose only document is `README.md`
- **THEN** `index.html` holds the navigation with the link to the Project review, and holds no element `devops-docs-search`

### Requirement: The title of a page of the Vue site holds its first heading

The `<title>` of each page that `devops docs site build --renderer vue` builds SHALL be the first heading of the page, a dash and the title of the site. When the first heading is equal to the title of the site, the `<title>` SHALL be the title of the site only.

#### Scenario: The title starts with the heading of the page

- **WHEN** `build_vue_docs_site()` runs with the site title `Demo` on a repository whose `README.md` starts with `# Frame Demo` and whose `docs/guide.md` starts with `# Install guide`
- **THEN** the titles are `Frame Demo — Demo` and `Install guide — Demo`, and a build with the site title `Frame Demo` gives the home page the title `Frame Demo`
