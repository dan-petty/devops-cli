# Spec Delta

## REMOVED Requirements

### Requirement: The stage Job takes a phase and a run folder
**Reason**: It demanded that the deleted phase `all` exits 2. Typer refuses each value that `--phase` does not list, so that check finds no fault of the product.
**Migration**: The requirement "The stage Job needs a phase and a run folder" keeps the behavior.

## ADDED Requirements

### Requirement: The stage Job needs a phase and a run folder
`devops roadmap stage --job-item <n> --confirm` SHALL take `--phase prepare|agent|publish` and `--work <folder>`. A phase SHALL need `--job-item`, `--confirm` and `--work`. The command SHALL refuse a call with no `--phase`. The command SHALL refuse `--source` with `--phase agent` and with `--phase publish`.

#### Scenario: A phase with no run folder
- **WHEN** `devops roadmap stage --job-item 1 --confirm --phase agent` runs with no `--work`
- **THEN** the command exits 1, names `--work` and runs no phase

#### Scenario: A source for publish
- **WHEN** `devops roadmap stage --job-item 1 --confirm --phase publish --work <folder> --source <clone>` runs
- **THEN** the command exits 1, names `--source` and runs no phase
