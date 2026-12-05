# openspec-archive Specification

## Purpose
The archive command moves a finished change into the archive and proves it with the folders on disk, so that a pull request never goes on without its archive commit.

## Requirements

### Requirement: The archive is proved on disk
After `openspec archive` exits 0, `devops openspec archive <change>` SHALL check that the folder `openspec/changes/<change>` is gone and that a new folder `openspec/changes/archive/<date>-<change>` exists. If a check fails, the command SHALL exit 1 with a message that names the change and the folder, and SHALL NOT print `Archived`.

#### Scenario: The tool exits 0 and moves nothing
- **WHEN** `openspec archive` exits 0 and the change folder is still there
- **THEN** the command exits 1 and names the change and the folder that is still there

#### Scenario: The tool removes the folder and makes no archive folder
- **WHEN** `openspec archive` exits 0, the change folder is gone, and no new archive folder exists
- **THEN** the command exits 1 and names the change and the archive folder

#### Scenario: The folder moved
- **WHEN** `openspec archive` moves the change folder to `openspec/changes/archive/<date>-<change>`
- **THEN** the command runs the validation and prints `Archived`

### Requirement: A dry run archives nothing
In a dry run, `devops openspec archive <change>` SHALL start no process. It SHALL list the `openspec` commands it would run, including `openspec instructions apply --change <change> --json` before `openspec archive <change> --yes`, and print `Would archive <change>`. It SHALL NOT print `Archived`.

#### Scenario: Dry run by variable
- **WHEN** `DEVOPS_CLI_DRY_RUN=1` is set and the user runs `devops openspec archive <change>`
- **THEN** the output lists `openspec instructions apply --change <change> --json` before `openspec archive <change> --yes` and `openspec validate --all --strict`, says `Would archive <change>`, and no `openspec` process starts

### Requirement: Archive reads the working checkout
`devops openspec archive` SHALL archive the change of the checkout that holds the current working directory, including a linked worktree of another repository below a workspace.

#### Scenario: Archive from a linked worktree
- **WHEN** `devops openspec archive <change>` runs from a linked worktree of a temporary clone below a temporary workspace
- **THEN** the change is archived under `openspec/changes/archive/` in that linked worktree and not in the outer workspace checkout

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
