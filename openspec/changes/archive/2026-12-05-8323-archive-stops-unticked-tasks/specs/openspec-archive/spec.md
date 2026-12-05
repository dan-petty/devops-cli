## MODIFIED Requirements

### Requirement: A dry run archives nothing
In a dry run, `devops openspec archive <change>` SHALL start no process. It SHALL list the `openspec` commands it would run, including `openspec instructions apply --change <change> --json` before `openspec archive <change> --yes`, and print `Would archive <change>`. It SHALL NOT print `Archived`.

#### Scenario: Dry run by variable
- **WHEN** `DEVOPS_CLI_DRY_RUN=1` is set and the user runs `devops openspec archive <change>`
- **THEN** the output lists `openspec instructions apply --change <change> --json` before `openspec archive <change> --yes` and `openspec validate --all --strict`, says `Would archive <change>`, and no `openspec` process starts

## ADDED Requirements

### Requirement: Archive stops before the move on an open task
`archive_change` SHALL raise `ToolExecutionError` before it runs `openspec archive` when `openspec instructions apply --change <change> --json` reports any task with `done` false or `progress.remaining` above 0, and SHALL name the `description` of each open task without altering `tasks.md`.

#### Scenario: One or more open tasks stop the archive
- **WHEN** `openspec instructions apply --change <change> --json` reports open tasks with `done` false
- **THEN** `archive_change` raises `ToolExecutionError` naming every open task description, leaves `tasks.md` unchanged byte-for-byte, and runs no `archive` command

### Requirement: Failed instructions command stops before the move
`archive_change` SHALL raise `ToolExecutionError` before it runs `openspec archive` when `openspec instructions apply --change <change> --json` exits non-zero.

#### Scenario: Instructions command exits non-zero
- **WHEN** `openspec instructions apply --change <change> --json` exits 1 with output `no change`
- **THEN** `archive_change` raises `ToolExecutionError` whose message holds `no change` and exit code `1`, and runs no `archive` command

### Requirement: Done or empty tasks proceed to archive
`archive_change` SHALL run `openspec archive` and `openspec validate` when `progress.remaining` is 0 and no task has `done` false, including changes with an empty task list.

#### Scenario: Empty task list proceeds
- **WHEN** `openspec instructions apply --change <change> --json` returns an empty `tasks` list with `progress.remaining` 0
- **THEN** `archive_change` runs `openspec archive <change> --yes` before `openspec validate --all --strict`
