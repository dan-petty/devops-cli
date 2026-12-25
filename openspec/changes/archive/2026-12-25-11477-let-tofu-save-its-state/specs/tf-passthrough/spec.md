## ADDED Requirements

### Requirement: A stopped command that writes the state lets tofu save it
`devops tf` SHALL run the `tofu` child of `apply`, `destroy`, `import`, `deploy-cloud`, the apply of `converge`, and `state` with any subcommand but `list`, `show` and `pull`, with the `interrupt_grace` of `DEFAULT_TF_INTERRUPT_GRACE_SECONDS`. Each other `tofu` child SHALL run without it. When a stop ends a captured child of `apply`, `destroy`, `import`, `state` or `deploy-cloud` that has the grace, the command SHALL show what the child wrote, with known secrets masked.

#### Scenario: One Ctrl+C in an approved apply
- **WHEN** a person presses Ctrl+C one time while `devops tf apply --auto-approve <dir>` applies
- **THEN** `tofu` gets one SIGINT and no SIGTERM, and the command shows the output of `tofu` and exits with 130

#### Scenario: The limit of an approved apply
- **WHEN** `devops tf apply --auto-approve <dir>` reaches the limit of 1800 s
- **THEN** `tofu` gets one SIGINT and up to 600 s to save its state, and the command shows the output of `tofu` and exits with 1

#### Scenario: A command that only reads
- **WHEN** a person presses Ctrl+C while `devops tf plan <dir>` runs
- **THEN** `tofu` gets the stop of any other child, and the command does not show the partial output
