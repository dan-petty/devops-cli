## ADDED Requirements

### Requirement: The monitor accepts --allow-draft

`devops pr monitor` SHALL accept `--allow-draft`, and with it SHALL pass `ReadinessOptions(allow_draft=True)` to `assess_merge_readiness`, so a draft is a warning and not a blocker. Without the option, a draft SHALL remain a blocker.

#### Scenario: A green draft with the flag

- **WHEN** a green draft pull request runs `devops pr monitor --allow-draft`
- **THEN** the command exits 0

#### Scenario: A green draft without the flag

- **WHEN** the same green draft pull request runs `devops pr monitor` without `--allow-draft`
- **THEN** the command exits 2

### Requirement: The monitor exits with a verdict code

`devops pr monitor` SHALL exit 0 when the pull request is ready or merged. It SHALL exit 1 for a failed or unread check, 2 for another blocker or a closed pull request, and 3 when the timeout passes. A non-zero exit SHALL be a verdict exit, not a command error.

#### Scenario: A blocker exits 2

- **WHEN** a pull request has a blocker other than a failed check
- **THEN** `devops pr monitor` exits 2

#### Scenario: A timeout exits 3

- **WHEN** a check still runs when the timeout passes
- **THEN** `devops pr monitor` exits 3
