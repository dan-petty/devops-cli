# review-extra-guard Specification

## Purpose

Ensure every test environment installs `lizard` via the `dev` dependency group.

## Requirements

### Requirement: Test environment includes review analyzer
`pyproject.toml` SHALL declare `lizard` with an exact version in `[dependency-groups] dev` so plain `uv run` test runs install it without `--extra review`.

#### Scenario: Dev dependency group installs lizard
- **WHEN** `uv export --frozen --only-dev --no-emit-project` runs
- **THEN** the exported requirements include `lizard` with the version that `pyproject.toml` declares
