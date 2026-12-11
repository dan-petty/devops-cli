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

### Requirement: Archive accepts the yes option of the upstream tool
`devops openspec archive` SHALL accept `-y` and `--yes`, the confirmation option of upstream `openspec archive`, and SHALL pass `--yes` to the upstream `openspec archive` call with or without the option, so the option changes nothing.

#### Scenario: A run with the option archives
- **WHEN** a test runs `devops openspec archive <change> --yes` over a change that the doubled `openspec` process moves to the archive folder
- **THEN** the run exits 0, records the upstream call `archive <change> --yes`, and prints `Archived`

#### Scenario: A dry run accepts the option in both forms and plans the same call
- **WHEN** a test runs `devops openspec archive <change> --dry-run`, `devops openspec archive <change> --yes --dry-run` and `devops openspec archive <change> -y --dry-run`
- **THEN** each run exits 0, starts no `openspec` process, and prints the same planned command `openspec archive <change> --yes`

### Requirement: The yes option help explains the pass-through
The help of `-y/--yes` SHALL say that the command always passes `--yes` to upstream `openspec archive` and that the option changes nothing.

#### Scenario: The option help line
- **WHEN** a test runs `devops openspec archive --help`
- **THEN** the output holds `-y, --yes` and a help line that says the command always passes `--yes` upstream and that the option changes nothing

### Requirement: Archive help names the upstream call without the yes form
The help of `devops openspec archive` SHALL name the upstream `openspec archive` call and SHALL say that the call runs with no prompt. It SHALL NOT show the form `openspec archive <change> --yes`.

#### Scenario: The archive help text
- **WHEN** a test runs `devops openspec archive --help`
- **THEN** the output holds "with no prompt" and holds no `openspec archive <change> --yes`
