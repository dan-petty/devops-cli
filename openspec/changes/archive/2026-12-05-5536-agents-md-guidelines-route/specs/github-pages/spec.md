# github-pages Specification

## MODIFIED Requirements

### Requirement: devops gh pages verify checks zensical.toml

`devops gh pages verify` SHALL read `zensical.toml` at the project root, and SHALL pass only when that file is valid TOML with a value for each of `site_name`, `site_url` and `repo_url` in its `[project]` table, `docs/` holds a Markdown file, and `site_url` equals `CONST_DOCS_SITE_URL` whenever the repository holds `docs/guidelines/index.md`.

#### Scenario: A complete zensical.toml passes

- **WHEN** `zensical.toml` sets `site_name`, `site_url` and `repo_url`, and `docs/` holds a Markdown file
- **THEN** the check passes and reports that the Zensical configuration is valid

#### Scenario: A missing zensical.toml fails

- **WHEN** the project root has no `zensical.toml`, and a `mkdocs.yml` sets the site settings
- **THEN** the check fails and the diagnostic names `zensical.toml`

#### Scenario: A zensical.toml with missing settings fails

- **WHEN** `zensical.toml` sets `site_name` only
- **THEN** the check fails and the diagnostic names `site_url` and `repo_url`

#### Scenario: A zensical.toml that is not TOML fails

- **WHEN** `zensical.toml` holds a table header with no closing bracket
- **THEN** the check fails and the diagnostic names the invalid TOML syntax

#### Scenario: Repository holding guidelines verifies matching site_url

- **WHEN** `devops gh pages verify` runs in a repository holding `docs/guidelines/index.md` whose `zensical.toml` `site_url` differs from `CONST_DOCS_SITE_URL`
- **THEN** verification fails and names `CONST_DOCS_SITE_URL` and `zensical.toml`
