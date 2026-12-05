## MODIFIED Requirements

### Requirement: Pre-commit hook and runner tool pin rumdl
`.pre-commit-config.yaml` SHALL configure `rvben/rumdl-pre-commit` (`id: rumdl-check`) on Markdown files and `RUNNER_TOOLS` SHALL declare `rumdl` with `hook:rumdl-check`.

#### Scenario: Runner tool table holds rumdl for hook:rumdl-check
- **WHEN** `RUNNER_TOOLS` is inspected
- **THEN** `rumdl` is registered with source `ToolSource.CHECKOUT` and `"hook:rumdl-check"` in `needed_by`
