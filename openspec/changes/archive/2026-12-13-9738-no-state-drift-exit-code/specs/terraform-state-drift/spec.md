## MODIFIED Requirements

### Requirement: Uninitialized directory reports state unavailable
When a directory is not initialized with `.terraform`, or when `tofu show -json` reads no state, drift detection SHALL report that state is unavailable. It SHALL name `tofu init` and exit `1`, because it did no drift check.

#### Scenario: Running drift on uninitialized directory
- **WHEN** `devops tf drift` runs on a directory lacking a `.terraform` directory
- **THEN** the command warns that state is unavailable, advises running `tofu init`, and exits `1`

#### Scenario: JSON output on an uninitialized directory
- **WHEN** `devops tf drift --json` runs on a directory lacking a `.terraform` directory
- **THEN** the command writes a drift report with `state_present` false and exits `1`

#### Scenario: tofu show writes no state
- **WHEN** `devops tf drift` runs in a directory with `.terraform`, and a fake `tofu show -json` exits `0` and writes no output
- **THEN** the command warns that state is unavailable, runs no `tofu plan`, and exits `1`
