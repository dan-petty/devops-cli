## ADDED Requirements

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

## MODIFIED Requirements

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
