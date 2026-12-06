## ADDED Requirements

### Requirement: The Renovate config groups logfire with opentelemetry and allows coupled beta releases
The `packageRules` of `.github/renovate.json` SHALL group `logfire`, `logfire-sdk`, and `/^opentelemetry-/`, set `ignoreUnstable: false` on the `0.x` beta packages so they move with `1.x` updates, and skip incompatible releases with `!=<version>` clauses in `allowedVersions`.

#### Scenario: The opentelemetry config validates
- **WHEN** a person runs `npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`
- **THEN** the command exits 0

#### Scenario: The main lock resolves with current opentelemetry pins
- **WHEN** a person runs `uv lock --check` on a checkout of main
- **THEN** the command exits 0, with `logfire` and `opentelemetry` at the versions that `pyproject.toml` pins
