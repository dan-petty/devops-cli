## REMOVED Requirements

### Requirement: A usage error prints one hint line for a known wrong command or flag
**Reason**: `devops pr merge` and `devops gh pr merge` now exist (#9564), so the `By-design command removal shows policy hint` scenario is removed.
**Migration**: Replaced by `A usage error prints one hint line for a known wrong command or option` below, which keeps all remaining usage-hint scenarios.

## ADDED Requirements

### Requirement: A usage error prints one hint line for a known wrong command or option
When a CLI command fails with a Click usage error that matches an entry in `usage_hints.yaml`, or matches another command path by exact word or hyphen/underscore split across the command tree, the CLI SHALL print one hint line after Click's error box, run no command, and still exit with code 2.

#### Scenario: Known command synonyms suggest the real command
- **WHEN** a user runs `devops roadmap show 1` *(example)* or `devops pr show 1` *(example)*
- **THEN** the CLI exits with code 2 and prints a hint naming `devops roadmap explain <n>` or `devops pr view <n>` respectively

#### Scenario: External tool commands point to both tools
- **WHEN** a user runs `devops openspec validate` or `devops openspec list`
- **THEN** the CLI exits with code 2 and prints a hint naming the OpenSpec CLI command

#### Scenario: Interim gh flags point to devops gh api endpoints
- **WHEN** a user runs `devops gh issue view 1 --json number` or `devops pr comment 1`
- **THEN** the CLI exits with code 2 and prints the corresponding `devops gh api` command hint

#### Scenario: Cross-group lookup resolves split words without prefix matching
- **WHEN** a user runs `devops ai cost-report` *(example)*
- **THEN** the CLI prints `Did you mean: devops ai cost report` and exits with code 2
- **AND** a partial prefix such as `devops ai repo` *(example)* does not emit a cross-group hint

## MODIFIED Requirements

### Requirement: Usage error telemetry records whether a hint was shown
`UsageErrorRecord`, the usage ledger JSONL entry, and the `cli_usage_error` log record (`usage.hinted`) SHALL include a boolean `hinted` field that is `true` when an extra hint line matched and `false` otherwise.

#### Scenario: Telemetry records hinted status accurately
- **WHEN** `devops roadmap show 1` *(example)* fails with a hint and `devops gh prr list` *(example)* fails without an extra hint
- **THEN** the ledger record and `usage.hinted` log attribute are `true` for `roadmap show` and `false` for `gh prr`
