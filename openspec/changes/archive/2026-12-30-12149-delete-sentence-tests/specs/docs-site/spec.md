# Spec Delta

## MODIFIED Requirements

### Requirement: The home page of the Vue site starts with its document

The home page that `devops docs site build --renderer vue` builds SHALL start its main part with the text of the home document. It SHALL hold no summary card, and its footer SHALL hold the version and the commit of the build.

#### Scenario: The home page holds no summary card

- **WHEN** `build_vue_docs_site()` runs on a repository that holds `README.md` and `version.txt`
- **THEN** the first element of the main part of `index.html` is the first heading of `README.md`, and the footer holds the version and the short commit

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
