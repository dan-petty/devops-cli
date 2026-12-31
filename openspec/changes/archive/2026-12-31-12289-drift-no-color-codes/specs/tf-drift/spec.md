# Spec Delta

## MODIFIED Requirements

### Requirement: Drift plan command flags

The drift plan SHALL run `tofu plan -no-color -refresh-only -detailed-exitcode -lock=false -out=<plan file>` and SHALL NOT pass `-json`. The drift check SHALL read the state with `tofu show -json -no-color` and the saved plan with `tofu show -json -no-color <plan file>`, so that the error text of a failed step holds no color code.

#### Scenario: Drift plan argv

- **WHEN** a test calls `read_plan_drift` on an initialized directory with a process fake recording calls
- **THEN** the recorded `tofu plan` argv includes `-no-color`, `-refresh-only`, `-detailed-exitcode`, `-lock=false`, and `-out=<plan file>`, and does not include `-json`
- **AND** the recorded `tofu show` argv is `tofu show -json -no-color <plan file>`

#### Scenario: State read argv

- **WHEN** `devops tf drift <dir>` reads the state of an initialized directory
- **THEN** the recorded argv is `tofu show -json -no-color`
