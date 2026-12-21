# Spec Delta

## ADDED Requirements

### Requirement: A repository keeps a root document out of its site

`devops docs site build` SHALL leave out each root document that the key `docs.unpublished` of the project profile names, with the two renderers. The site SHALL hold no page, no navigation entry and no search entry for the document, the build SHALL NOT need its file, and a link from a published page to it SHALL become a GitHub link at the build commit. A repository that names no document SHALL get each root document that it holds as a page.

#### Scenario: The Vue site leaves out a named document

- **WHEN** `build_vue_docs_site()` runs with `strict` on a repository that holds `README.md`, `AGENTS.md`, `CHANGELOG.md` and `docs/guide.md`, and its project file sets `[docs] unpublished = ["AGENTS.md"]`
- **THEN** the build passes with the pages of `README.md`, `CHANGELOG.md` and `docs/guide.md`, `search-index.json` and the home page hold no entry and no link for the page `AGENTS/`, and the link of `README.md` to `AGENTS.md` goes to the file on GitHub at the build commit

#### Scenario: A repository names no document

- **WHEN** `build_vue_docs_site()` runs on the same repository with no project file, and on it with `[docs] unpublished = []`
- **THEN** the two sites hold the same files, and the page `AGENTS/` is one of them

#### Scenario: The Zensical stage leaves out a named document

- **WHEN** `stage_site()` runs on a repository whose project file sets `[docs] unpublished = ["CONTEXT.md", "AGENTS.md"]` and that holds no `AGENTS.md`
- **THEN** the stage holds the 6 other root documents, and the link of `README.md` to `CONTEXT.md` goes to the file on GitHub at the build commit

#### Scenario: The navigation file of a Vue site lists a document that is left out

- **WHEN** `.nav.yml` holds a group whose only entry is `AGENTS.md`, the project file sets `[docs] unpublished = ["AGENTS.md", "CHANGELOG.md"]`, and `build_vue_docs_site()` runs with `strict`
- **THEN** the build passes, and the home page holds no link to `AGENTS/` and no heading of the group

### Requirement: The site refuses a name that it cannot leave out

The docs site build SHALL raise `DocsSiteError` before it writes a file when `docs.unpublished` holds a name that is not a root document of the site, or the name `README.md`, which is the home page. The error SHALL name the project file and SHALL hold the refused names in its details. It SHALL raise `ConfigurationError` and write no file when the project file is not valid.

#### Scenario: A name that is not a root document

- **WHEN** the project file sets `[docs] unpublished = ["NOTES.md"]` and `build_vue_docs_site()` or `stage_site()` runs
- **THEN** `DocsSiteError` has the code `DOCS_SITE_INVALID` and the details `{"refused": ["NOTES.md"]}`, and the output folder does not exist

#### Scenario: The home page

- **WHEN** the project file sets `[docs] unpublished = ["README.md", "AGENTS.md"]`
- **THEN** `DocsSiteError` has the details `{"refused": ["README.md"]}`

#### Scenario: A project file that is not valid

- **WHEN** the project file holds the unknown key `[docs] unpublish = []` and `build_vue_docs_site()` or `stage_site()` runs
- **THEN** each raises `ConfigurationError` and writes no folder
