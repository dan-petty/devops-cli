# devcontainer-doctor Specification

## Purpose

How `devops devcontainer doctor` reports what a workstation still needs: its checks, the state of each row, the command that fixes a row, and what it never prints or writes.

## Requirements

### Requirement: The command gives a row for each gap and an exit code
`devops devcontainer doctor` SHALL print rows for the checks Environment, Git hooks, Settings paths, Credentials, Sign-ins and Plugins. Each row SHALL have a name, a state (`ok`, `warn` or `fail`), the evidence, and the command that fixes it. With `--json`, the list `rows` SHALL hold an object with the keys `name`, `state`, `evidence` and `fix` for each row. The command SHALL exit 1 when a row has the state `fail`, and 0 when no row has it.

#### Scenario: A workstation that needs nothing
- **WHEN** a test runs the command with `--json` on a workstation with no gap
- **THEN** the command exits 0, and `rows` holds a row for each of the six checks

#### Scenario: A row in the state warn
- **WHEN** the keyring is locked and each other check passes
- **THEN** the rows Credentials and Sign-ins have the state `warn`, and the command exits 0

### Requirement: Each fix is complete in a narrow terminal
Without `--json`, `devops devcontainer doctor` SHALL print the name, the state and the evidence of the rows as a table, and each fix one time on a line of its own below the table. It SHALL not cut the evidence or a fix, at any width of the terminal.

#### Scenario: A terminal of 80 columns
- **WHEN** a test runs the command at 80 columns with a fix that is longer than 80 characters
- **THEN** each fix of the `--json` output is a complete line of the output
- **AND** the output holds no ellipsis

### Requirement: The checks of the checkouts name the clone and the fix
The command SHALL check the workspace folder when it is a checkout, each own clone of `workspace-clone-hooks` and each own checkout of `gitea.extra_checkouts`. Environment SHALL fail for a Python project for which `uv sync --all-groups --all-extras --check` does not exit 0, and for a `package.json` with no `node_modules`. Git hooks SHALL fail when a type of `default_install_hook_types` has no hook. Each fix SHALL run from the workspace folder.

#### Scenario: A new clone and its fixes
- **WHEN** an own clone has no `.venv` and no hooks
- **THEN** the command exits 1, and the fixes name `uv sync --all-groups --all-extras` and `uv run pre-commit install`
- **AND** after both fixes a second run exits 0

#### Scenario: A clone with no Node.js packages
- **WHEN** an own clone has a `package.json`, a `package-lock.json` and no `node_modules`
- **THEN** the row Environment fails with the fix `npm ci`

#### Scenario: A clone of another owner
- **WHEN** a clone of another owner has no `.venv` and no hooks
- **THEN** no row names it

### Requirement: A settings path that does not exist names its key
Settings paths SHALL fail for each absolute path in the settings that does not exist, and for each such entry of `gitea.extra_checkouts`. The evidence SHALL name the key, and the fix SHALL be `devops config set` with that key. The paths of the section `data` SHALL not count.

#### Scenario: A path of the old workstation
- **WHEN** `workspace.file` names a file that does not exist
- **THEN** the command exits 1 with a row that names `workspace.file`

### Requirement: The credentials check shows no value
Credentials SHALL fail when a service in the settings needs a credential that has no value, and SHALL give `warn` for a service that can answer without one. No output of the command SHALL hold the value of a credential, or the value of a plugin option.

#### Scenario: A planted credential
- **WHEN** `gitea.token` has a planted value and a test runs the command as a table and with `--json`
- **THEN** the output names `gitea.token` and does not hold the planted value

### Requirement: The sign-ins check asks GitHub and the cluster
Sign-ins SHALL fail when `gh auth status` does not exit 0, and when the cluster of `k8s.context` does not let the user read pods. It SHALL not ask minikube. With a locked keyring it SHALL give `warn` for GitHub and not start `gh`.

#### Scenario: No GitHub sign-in
- **WHEN** `gh auth status` exits 1
- **THEN** the command exits 1 with the fix `gh auth login`

### Requirement: The plugins check names a plugin that is not ready
Plugins SHALL fail for each plugin that `.claude/settings.json` of the workspace turns on when Claude Code does not load it, and when a required option has no value. The evidence SHALL name the plugin and the option. The fix SHALL be `claude plugin install` or `/plugin configure` with the name of the plugin.

#### Scenario: A required option with no value
- **WHEN** the settings turn on a plugin whose required option `apiKey` has no value
- **THEN** the command exits 1 with a row that names the plugin and `apiKey`

### Requirement: The command writes no file
The command SHALL change no file of the workspace, of the settings or of the hook folders. It SHALL not start `claude` when the state file of Claude Code does not exist, because the first run writes that file.

#### Scenario: The files before and after a run
- **WHEN** a test records the content and the time of each file of the workspace, the settings and the home folder before a run
- **THEN** each file is unchanged after the run

### Requirement: A start names the command when something is missing
`devops devcontainer post-start` SHALL make the checks Environment, Git hooks, Settings paths and Plugins, and SHALL print one line that names `devops devcontainer doctor` when one of their rows fails.

#### Scenario: A clone with no environment
- **WHEN** a test runs `devops devcontainer post-start` with an own clone that has no `.venv`
- **THEN** one line of the output names `devops devcontainer doctor`
