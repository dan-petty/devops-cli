## MODIFIED Requirements

### Requirement: The Renovate config moves pydantic-ai and fastmcp together and skips a release that no lock can hold
The `packageRules` of `.github/renovate.json` SHALL put `pydantic-ai`, `pydantic-ai-slim`, `pydantic-ai-harness` and `fastmcp` in one group, so one pull request moves a pydantic-ai cap on `fastmcp-slim` and the `fastmcp` pin together. A rule that skips releases SHALL name each skipped release with `!=<version>` clauses in `allowedVersions` and SHALL NOT block each later release. The file SHALL hold no rule for a package that no file of the repository names.

#### Scenario: The config validates
- **WHEN** a person runs `npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`
- **THEN** the command exits 0

#### Scenario: The pinned set resolves
- **WHEN** a person runs `uv lock --check` on a checkout of main
- **THEN** the command exits 0, with pydantic-ai and fastmcp at the versions that `pyproject.toml` pins
