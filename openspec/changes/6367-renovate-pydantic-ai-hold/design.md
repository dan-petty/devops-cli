# Design

## Decisions
- Skip exactly the release that conflicts: `allowedVersions: "!=2.78.0"` for pydantic-ai and pydantic-ai-slim, and `"!=0.78.0"` for pydantic-ai-harness. The skip lifts itself with the next release, so no person must remember it. The limit is one release per package.
- Group pydantic-ai, pydantic-ai-slim, pydantic-ai-harness and fastmcp as `pydantic-ai`. Each pydantic-ai-slim release caps fastmcp-slim, and the harness pins pydantic-ai-slim, so the four move in one pull request, and the check of that pull request shows the conflict before a merge.
- Leave `pyproject.toml` and `uv.lock` as they are. Main already holds a set that resolves.
- Delete the `kjanat/actionlint` rule: no file names that image (`git grep kjanat -- .github Dockerfile .devcontainer`).

## Rejected alternatives
- Pin `<2.78.0` for pydantic-ai and `<0.78.0` for the harness. A range blocks each later release, so the hold needs a person to lift it. The evidence is `pydantic-ai-slim` 2.77.0 (`fastmcp-slim<5`) against 2.78.0 (`<4.2.6`): only one release conflicts.
- Move fastmcp to 4.2.5. It resolves with pydantic-ai 2.78.0, but it takes the runtime dependency back one release for a cap that the next pydantic-ai release can lift.
- Rebase #8173. The pull request carries no `uv.lock` and the resolver error is the same after a rebase (probe: `uv lock` exits 1).
