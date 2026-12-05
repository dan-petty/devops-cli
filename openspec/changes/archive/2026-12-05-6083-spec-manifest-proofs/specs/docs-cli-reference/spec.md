## MODIFIED Requirements

### Requirement: The CLI reference tab of the docs site opens on the index
The `CLI reference` tab of `.nav.yml` SHALL list `docs/CLI_REFERENCE.md` as its first page, with the title `Index`, and then the pages of `docs/commands/`.

#### Scenario: The nav of the CLI reference tab
- **WHEN** `uv run devops docs site build --strict` builds the docs site using `.nav.yml`
- **THEN** the `CLI reference` tab opens on `docs/CLI_REFERENCE.md` and includes `docs/commands/*.md`
