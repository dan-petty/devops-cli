## MODIFIED Requirements

### Requirement: Command reference is current
The generated command reference SHALL show `devcontainer init` with no `--published` and no `--python`.

#### Scenario: Docs row of static analysis
- **WHEN** `uv run pre-commit run docs-check --hook-stage manual --all-files` runs on the change.
- **THEN** The hook `docs-check` reports a pass and no stale generated document.
