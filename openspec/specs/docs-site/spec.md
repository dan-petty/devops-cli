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

### Requirement: Diagram generator emits flowchart
`src/devops_cli/ai/diagram.py` SHALL emit `flowchart TD` for `generate_architecture_diagram` and `flowchart LR` for `generate_threat_diagram`.

#### Scenario: Generator tests assert flowchart headers
- **WHEN** `uv run pytest tests/ai/test_ai_diagram.py` runs
- **THEN** both generated diagrams start with `flowchart` and contain no `graph` header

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
`devops docs site build --renderer vue` SHALL build a self-hosted static GitHub Pages site styled with the shared Vue 3, Hummingbird, and OpenUI bundle (`assets/ui/devops-ui.css`, `assets/ui/devops-ui.iife.js`), client-side `search-index.json`, `.nojekyll`, and `devops-build-commit` meta tags for any repository with or without `zensical.toml` or `.nav.yml`.

#### Scenario: Minimal repository builds a complete Vue and Hummingbird Pages site
- **WHEN** `build_vue_docs_site()` runs on a repository containing `README.md` and `docs/guide.md` with no `zensical.toml` and no `.nav.yml`.
- **THEN** The output directory holds `index.html`, `docs/guide/index.html`, `search-index.json`, `.nojekyll`, and `assets/ui/devops-ui.{css,iife.js}`, holds zero `.md` files and zero external asset URLs, rewrites relative `.md` links and non-published repo file links, and passes `--strict` validation.

### Requirement: The home page of the Vue site starts with its document

The home page that `devops docs site build --renderer vue` builds SHALL start its main part with the text of the home document. It SHALL hold no summary card, and its footer SHALL hold the version and the commit of the build.

#### Scenario: The home page holds no summary card

- **WHEN** `build_vue_docs_site()` runs on a repository that holds `README.md` and `version.txt`
- **THEN** the first element of the main part of `index.html` is the first heading of `README.md`, the page holds no `devops-openui-slot`, no `docs-page-data` and no `summary_text`, and the footer holds the version and the short commit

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
