# Design

## Decisions

1. **Compute `guidelines_link` in `parse_project_metadata`**: `generate_agents_md` only receives `ProjectMetadata`, so resolving local `docs/guidelines/index.md` vs `<CONST_DOCS_SITE_URL>docs/guidelines/` in `parse_project_metadata` keeps template rendering pure.
2. **Fixed topic-agnostic row in `AGENTS.md.j2`**: Render `| apply a shared guideline | [{{ guidelines_link }}]({{ guidelines_link }}) |` without naming individual guidelines, keeping generated files identical as guidelines evolve and staying under `CONST_AGENTS_MD_MAX_CHARS`.
3. **Verify `site_url == CONST_DOCS_SITE_URL` inside `devops gh pages verify`**: Only repositories holding `docs/guidelines/index.md` enforce matching `site_url`, avoiding a brittle test that parses `zensical.toml`.

## Rejected alternatives

- **Add guidelines to `CONST_AGENTS_MD_ROUTES`**: Only emits rows for files existing in the target, omitting the link in other repositories.
- **Hardcode the site URL in `AGENTS.md.j2`**: Prevents devops-cli from linking its own local `docs/guidelines/index.md`.
