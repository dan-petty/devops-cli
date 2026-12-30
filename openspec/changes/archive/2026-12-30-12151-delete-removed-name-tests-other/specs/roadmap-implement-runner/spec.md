# Spec Delta

## ADDED Requirements

### Requirement: The runner image holds Kilo
The runner image SHALL hold `kilo`, which the stage Job starts, and `RUNNER_TOOLS` SHALL name it as a tool of the image.

#### Scenario: The smoke test of the runner image
- **WHEN** `python -m devops_cli.roadmap.runner_tools` runs in the built runner image
- **THEN** `kilo --version` exits 0, and the command exits 1 and names `kilo` when the image does not hold it

## REMOVED Requirements

### Requirement: Runner tool registry holds Kilo
**Reason**: The scenario compared one entry of a table with a copy of the entry.
**Migration**: Replaced by "The runner image holds Kilo".
