# Spec Delta

## REMOVED Requirements

### Requirement: Non-model row and zero-request dry run
**Reason**: One part of the requirement asks only that the command `devops roadmap retitle` *(example)* and the setting `ai.tasks.retitle` stay absent. The CLI and the configuration refuse each unknown name, so that part finds no fault. The row and the dry run are behavior and stay.
**Migration**: The requirement `Retitle row with no model and a dry run with no request` holds the row and the dry run. `devops roadmap step retitle` runs the step.

## ADDED Requirements

### Requirement: Retitle row with no model and a dry run with no request
`NO_MODEL_ROWS` SHALL include `retitle`, `MODEL_ROWS` SHALL omit `retitle`, and `devops roadmap step retitle --dry-run` SHALL send 0 requests and emit one JSON result line.

#### Scenario: Dry run
- **WHEN** `devops roadmap step retitle --dry-run` runs
- **THEN** `--dry-run` sends 0 GitHub or model requests
