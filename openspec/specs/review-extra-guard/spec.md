# review-extra-guard Specification

## Purpose

Ensure every test environment installs `lizard` via the `dev` dependency group and fails fast with the install command when absent.

## Requirements

### Requirement: Test environment includes review analyzer
`pyproject.toml` SHALL declare `lizard==1.26.1` in `[dependency-groups] dev` so plain `uv run` test runs install it without `--extra review`.

#### Scenario: Dev dependency group installs lizard
- **WHEN** `uv export --frozen --only-dev --no-emit-project` runs
- **THEN** the exported requirements include `lizard==1.26.1`
