# Spec Delta

## MODIFIED Requirements

### Requirement: Vue, Hummingbird, and OpenUI GitHub Pages site builder
`devops docs site build --renderer vue` SHALL build a static GitHub Pages site for any repository with or without `zensical.toml` or `.nav.yml`. The site SHALL hold the shared UI bundle (`assets/ui/devops-ui.css`, `assets/ui/devops-ui.iife.js`), the design stylesheet `assets/design/site.css`, `search-index.json`, `.nojekyll` and `devops-build-commit` meta tags. A page SHALL load only the Google Fonts stylesheet from another host.

#### Scenario: Minimal repository builds a complete Vue and Hummingbird Pages site
- **WHEN** `build_vue_docs_site()` runs on a repository containing `README.md` and `docs/guide.md` with no `zensical.toml` and no `.nav.yml`.
- **THEN** The output directory holds `index.html`, `docs/guide/index.html`, `search-index.json`, `.nojekyll`, and `assets/ui/devops-ui.{css,iife.js}`, holds zero `.md` files, loads no stylesheet and no script from another host but the Google Fonts stylesheet, rewrites relative `.md` links and non-published repo file links, and passes `--strict` validation.

## ADDED Requirements

### Requirement: Each page of the Vue site has the phosphor page frame

Each page that `devops docs site build --renderer vue` builds SHALL have the menu bar, the section rule and the 88x31 button of the phosphor layer, and SHALL load `assets/design/site.css` after the stylesheet of the UI bundle. `assets/design/site.css` SHALL hold the text of `devops_cli.design.docs_site_css()`. Each code block SHALL be a screen panel, and each table SHALL be in a scroll box that takes keyboard focus.

#### Scenario: A page holds the frame and the design stylesheet

- **WHEN** `build_vue_docs_site()` runs on a repository with the origin `https://github.com/example/frame-demo.git` that holds `README.md`, two other root documents and `docs/guide.md`
- **THEN** each page loads the Google Fonts link, `assets/ui/devops-ui.css` and `assets/design/site.css` in that order, holds a `phosphor-menu` with the brand `frame-demo` and a link `[G]itHub` to the repository, holds a section rule with the kicker `$ cat` and the path of its document, and holds no class `docs-shell`, `docs-grid`, `docs-sidebar`, `docs-prose` or `btn-outline`

#### Scenario: A code block is a screen panel and a table has a scroll box

- **WHEN** a document holds two code blocks and one table
- **THEN** its page holds two elements `<pre class="phosphor-screen docs-site__code">` and one element `<div class="docs-site__table" tabindex="0">` around the table

#### Scenario: The frame has no sideways scroll in Google Chrome

- **WHEN** Google Chrome opens the home page of a built site at 400 px and at 1280 px in the light and the dark color scheme
- **THEN** the page has no sideways scroll and no console error, the navigation is left of the text at 1280 px and under it at 400 px, a long line scrolls in the screen panel of its code block, and each text of the frame has a contrast of 4.5:1 or more on its background

### Requirement: The navigation of the Vue site starts with the home page

The default navigation of a site that `devops docs site build --renderer vue` builds SHALL have the home page as its first entry, and SHALL mark the entry of the open page with `aria-current="page"`. A site with one page and no external navigation link SHALL have no navigation and no search field.

#### Scenario: The home page is the first entry

- **WHEN** `build_vue_docs_site()` runs on a repository with no `.nav.yml` that holds `README.md`, `AGENTS.md`, `CHANGELOG.md` and `docs/guide.md`
- **THEN** the navigation of the home page lists `./`, `AGENTS/`, `CHANGELOG/` and `docs/guide/` in that order, and only the entry `./` has `aria-current="page"`

#### Scenario: A site with one page has no navigation

- **WHEN** `build_vue_docs_site()` runs on a repository whose only document is `README.md`
- **THEN** `index.html` holds no element `docs-site__nav` and no element `devops-docs-search`, and holds the menu bar and the theme switch

### Requirement: The title of a page of the Vue site holds its first heading

The `<title>` of each page that `devops docs site build --renderer vue` builds SHALL be the first heading of the page, a dash and the title of the site. When the first heading is equal to the title of the site, the `<title>` SHALL be the title of the site only.

#### Scenario: The title starts with the heading of the page

- **WHEN** `build_vue_docs_site()` runs with the site title `Demo` on a repository whose `README.md` starts with `# Frame Demo` and whose `docs/guide.md` starts with `# Install guide`
- **THEN** the titles are `Frame Demo — Demo` and `Install guide — Demo`, and a build with the site title `Frame Demo` gives the home page the title `Frame Demo`
