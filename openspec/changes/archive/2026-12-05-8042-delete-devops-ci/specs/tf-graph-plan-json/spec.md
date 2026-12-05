## MODIFIED Requirements

### Requirement: Documents lose the notify-plan row
The generated documents SHALL list no `devops tf notify-plan` command after its removal.

#### Scenario: The docs check passes
- **WHEN** `devops docs generate` regenerates the documents and `uv run pre-commit run docs-check --hook-stage manual --all-files` runs
- **THEN** the check passes with no `devops tf notify-plan` entry remaining
