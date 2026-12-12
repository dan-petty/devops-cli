## MODIFIED Requirements

### Requirement: Pre-commit hook and runner tool pin rumdl
`.pre-commit-config.yaml` SHALL configure `rvben/rumdl-pre-commit` (`id: rumdl-check`) on Markdown files and `RUNNER_TOOLS` SHALL declare `rumdl` with `hook:rumdl-check` and `job:docs-audit`. The devtools image SHALL give `rumdl` to the runner image, because the docs-audit step runs in that image with no setup of a checkout (#8889).

#### Scenario: Runner tool table holds rumdl for hook:rumdl-check
- **WHEN** `RUNNER_TOOLS` is inspected
- **THEN** `rumdl` is registered with source `ToolSource.DEVTOOLS`, and its `needed_by` holds `"hook:rumdl-check"` and `"job:docs-audit"`
