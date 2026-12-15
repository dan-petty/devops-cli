## MODIFIED Requirements

### Requirement: The documentation site provides an index home page

The site SHALL use `README.md` as its home page, as the first nav tab "Home". When built, the site root SHALL serve `index.html`. `docs/index.md` SHALL stay as the "Overview" page of the "Guides" tab.

#### Scenario: The documentation directory includes an index page

- **WHEN** `docs/index.md` is inspected
- **THEN** `docs/index.md` exists as a Markdown file with non-empty content
- **AND** `index.html` is generated at the site root during the build

#### Scenario: The home page is README.md

- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** its first entry is the tab "Home" with `README.md`

### Requirement: The built site holds no source Markdown file

The built site output SHALL contain no raw `.md` files. The `Docs Site Build` check SHALL fail when the built site holds a `.md` file or has no `index.html` at its root.

#### Scenario: The check verifies the built site

- **WHEN** `uv run pre-commit run actionlint --all-files --hook-stage manual` runs on `.github/workflows/docs-site.yml`
- **THEN** its job builds the site with `uv run devops docs site build --strict`
- **AND** a later step named "Verify Built Site Pages" checks the built site
