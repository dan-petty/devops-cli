# coverage-branch-measurement Specification

## Purpose
How the coverage gate measures branches as well as lines, so a conditional whose other side has no test fails the gate instead of passing it.

## Requirements

### Requirement: The coverage gate measures branches
The `[tool.coverage.run]` table of `pyproject.toml` SHALL set `branch = true`, so coverage.py measures both sides of each conditional in `make test` and in the shards.

#### Scenario: The coverage configuration enables branch measurement
- **WHEN** `uv run pre-commit run check-toml --all-files --hook-stage manual` validates `pyproject.toml` and `uv run coverage debug config` prints active coverage settings
- **THEN** coverage enables `branch: True`, `data_file: .data/.coverage`, and `parallel: True`

#### Scenario: The floor stays the owner's figure
- **WHEN** `uv run coverage debug config` prints `[tool.coverage.report]` settings and `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** coverage reports `fail_under: 85.0`
