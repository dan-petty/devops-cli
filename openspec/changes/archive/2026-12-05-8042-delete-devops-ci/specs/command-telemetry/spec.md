## ADDED Requirements

### Requirement: A usage error prints one hint line for a known wrong command or flag
When a CLI command fails with a Click usage error that matches an entry in `usage_hints.yaml`, or matches another command path by exact word or hyphen/underscore split across the command tree, the CLI SHALL print one hint line after Click's error box, run no command, and still exit with code 2.

#### Scenario: By-design command removal shows policy hint
- **WHEN** a user runs `devops pr merge 1` or `devops gh pr merge 1`
- **THEN** the CLI exits with code 2, prints Click's error box, and prints one hint line stating that only a person merges a pull request

#### Scenario: Known command synonyms suggest the real command
- **WHEN** a user runs `devops roadmap show 1` or `devops pr show 1`
- **THEN** the CLI exits with code 2 and prints a hint naming `devops roadmap explain <n>` or `devops pr view <n>` respectively

#### Scenario: External tool commands point to both tools
- **WHEN** a user runs `devops openspec validate` or `devops openspec list`
- **THEN** the CLI exits with code 2 and prints a hint naming the OpenSpec CLI command

#### Scenario: Interim gh flags point to devops gh api endpoints
- **WHEN** a user runs `devops gh issue view 1 --json number` or `devops pr comment 1`
- **THEN** the CLI exits with code 2 and prints the corresponding `devops gh api` command hint

#### Scenario: Cross-group lookup resolves split words without prefix matching
- **WHEN** a user runs `devops ai cost-report`
- **THEN** the CLI prints `Did you mean: devops ai cost report` and exits with code 2
- **AND** a partial prefix such as `devops ai repo` does not emit a cross-group hint

## MODIFIED Requirements

### Requirement: A group body sends the sub-command histogram point
A command group that runs its own body with no sub-command SHALL send one point to `devops_cli_subcommand_duration_seconds`, with the group in `command` and in `sub_command` and `ok` or `error` in `status`. A run with a sub-command SHALL send one point from that sub-command, and the group body SHALL send none.

#### Scenario: A group with no sub-command
- **WHEN** `devops gh` runs its body
- **THEN** the histogram has one point with `command` `gh`, `sub_command` `gh` and `status` `ok`

#### Scenario: A group with a sub-command
- **WHEN** `devops gh api user` runs
- **THEN** the histogram has one point with `command` `gh` and `sub_command` `gh api`

#### Scenario: A group body that fails
- **WHEN** the body of `devops gh` exits 1
- **THEN** its point holds `status` `error`

## REMOVED Requirements

### Requirement: Usage errors print one hint line for known wrong commands and flags
**Reason**: The requirement is rewritten for the hooks and targets that replace `devops ci` (#8042), and its scenarios change with it.
**Migration**: See the added requirement "A usage error prints one hint line for a known wrong command or flag".
