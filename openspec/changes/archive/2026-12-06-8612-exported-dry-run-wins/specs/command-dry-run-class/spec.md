## ADDED Requirements

### Requirement: Proxy dry-run forwarding omits injected --dry-run when a mode flag is active
When `DEVOPS_CLI_DRY_RUN` or root `--dry-run` forwards a command that already carries an explicit `--dry-run`, `--plan`, or `--confirm` option, `command_resolver` SHALL forward the arguments unchanged without adding `--dry-run` so commands with mutual-exclusion mode checks run their `is_dry_run()` preview path cleanly.

#### Scenario: roadmap implement with --confirm under DEVOPS_CLI_DRY_RUN=true
- **WHEN** `DEVOPS_CLI_DRY_RUN=true` is set and `devops roadmap implement --repo example/roadmap --item 7 --confirm` runs
- **THEN** `--dry-run` is not injected, the command exits 0 with its dry-run preview, and no cluster request is made
