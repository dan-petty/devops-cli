## RENAMED Requirements

- FROM: `### Requirement: The Renovate config moves pydantic-ai and fastmcp together`
- TO: `### Requirement: The Renovate config moves pydantic-ai with its harness and holds fastmcp alone`

## MODIFIED Requirements

### Requirement: The Renovate config moves pydantic-ai with its harness and holds fastmcp alone
The `packageRules` of `.github/renovate.json` SHALL put `pydantic-ai`, `pydantic-ai-slim` and `pydantic-ai-harness` in one group, and SHALL NOT put `fastmcp` in it, so a `fastmcp` release that `pydantic-ai-slim` caps cannot hold the group. The file SHALL hold no rule for a package that no file of the repository names.

#### Scenario: The config validates
- **WHEN** a person runs `npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`
- **THEN** the command exits 0

#### Scenario: The pinned set resolves
- **WHEN** a person runs `uv lock --check` on a checkout of main
- **THEN** the command exits 0, with pydantic-ai and fastmcp at the versions that `pyproject.toml` pins

#### Scenario: An unlockable fastmcp holds no other update
- **WHEN** a release of `fastmcp` that `pydantic-ai-slim` caps and a release of `pydantic-ai` that locks are both new
- **THEN** Renovate opens the pull request of `pydantic-ai` and opens none for `fastmcp`
