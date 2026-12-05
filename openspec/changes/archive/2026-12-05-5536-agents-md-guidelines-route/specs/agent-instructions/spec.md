# agent-instructions Specification

## Purpose

Route every generated `AGENTS.md` to shared repository guidelines via local `docs/guidelines/index.md` when present or `<CONST_DOCS_SITE_URL>docs/guidelines/` otherwise (#5536).

## ADDED Requirements

### Requirement: Shared guideline route in generated AGENTS.md
`generate_agents_md` SHALL always include a `Where to look` row for task `apply a shared guideline` pointing to `CONST_GUIDELINES_INDEX` (`docs/guidelines/index.md`) when that file exists in the target repository, and `<CONST_DOCS_SITE_URL>docs/guidelines/` otherwise, without naming individual guideline topics or files.

#### Scenario: Target without local guideline index
- **WHEN** `generate_agents_md(parse_project_metadata(tmp_path))` runs for a project with no `docs/guidelines/index.md`
- **THEN** the `Where to look` table includes `apply a shared guideline` linking `<CONST_DOCS_SITE_URL>docs/guidelines/`

#### Scenario: Target with local guideline index
- **WHEN** `generate_agents_md(parse_project_metadata(tmp_path))` runs for a project containing `docs/guidelines/index.md`
- **THEN** the `apply a shared guideline` row links `docs/guidelines/index.md`
