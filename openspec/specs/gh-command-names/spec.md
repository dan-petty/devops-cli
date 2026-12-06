# gh-command-names Specification

## Purpose
How `devops gh` names a command that does the work of a gh command, so that an agent that types the gh form reaches the command, and what a name that is not gh's does.

## Requirements

### Requirement: A devops gh command for a gh noun has the gh name
The `devops gh` group SHALL name each command that does the work of a gh command with gh's noun: `issue`, `pr`, `run`, `label`, `secret`, `project`, `api`, `status`, `repo`, `ruleset`, `variable` and `org`, where `devops gh status` passes through to `gh status` and accepts `--json`, `-q/--jq`, `-o/--org`, `-e/--exclude` and `-t/--template`. A plural group name and `rate_limit` SHALL be no command: each SHALL exit 2 with a usage error that names the gh name.

#### Scenario: The gh noun reaches the command
- **WHEN** user executes `devops gh issue --help`
- **THEN** the command exits 0

#### Scenario: The new gh nouns reach their command groups
- **WHEN** user executes `devops gh <noun> --help` for `repo`, `ruleset`, `variable`, and `org`
- **THEN** each command exits 0 with its group summary

#### Scenario: A plural name is a usage error
- **WHEN** user executes `devops gh` with the plural group `issues` and the command `list`
- **THEN** the command exits 2 and prints `No such command 'issues'. Did you mean 'issue'?`

#### Scenario: The underscore form of rate-limit is a usage error
- **WHEN** user executes `devops gh rate_limit list`
- **THEN** the command exits 2 and prints `No such command 'rate_limit'. Did you mean 'rate-limit'`

#### Scenario: devops gh status passes flags through to gh status
- **WHEN** a test executes `devops gh status --json number --org dan-petty --exclude dan-petty/old`
- **THEN** the runner receives `gh status --org dan-petty --exclude dan-petty/old --json number` and stdout prints the output unchanged

### Requirement: gh run list passes gh options unchanged
`devops gh run list` SHALL declare `-L/--limit`, `-b/--branch`, `-w/--workflow`, `-s/--status`, `--json`, `-q/--jq`, and `-R/--repo` with no `-n` or `-f/--format` option, SHALL forward only caller-supplied options to `gh run list`, and SHALL print `gh` output and exit code verbatim.

#### Scenario: Dry run prints gh run list argv
- **WHEN** `devops gh run list -L 5 -w ci.yml -s failure --json databaseId,status --jq .[0].status --dry-run` runs
- **THEN** it exits 0, prints the planned `gh run list` argv with all flags, and makes no process call

#### Scenario: Live output and exit code pass through
- **WHEN** `devops gh run list -L 5` runs and `gh` returns `[]` with exit code 3
- **THEN** the command prints `[]` and exits 3, while `-n` and `-f` exit 2

### Requirement: gh run view passes gh options unchanged
`devops gh run view <run_id>` SHALL declare `--log`, `--log-failed`, `-j/--job`, `--json`, `-q/--jq`, `-a/--attempt`, `--exit-status`, and `-R/--repo` and pass them through to `gh run view` with `DEFAULT_GH_RUN_LOG_TIMEOUT_SECONDS`.

#### Scenario: Dry run and JSON query on run view
- **WHEN** `devops gh run view 1 --json status --attempt 2 --exit-status --dry-run` runs
- **THEN** it exits 0 and prints the planned `gh run view 1 --json status --attempt 2 --exit-status` argv

### Requirement: gh run download passes gh options unchanged
`devops gh run download [<run_id>]` SHALL declare `-n/--name`, `-p/--pattern`, `-D/--dir`, and `-R/--repo` and pass them through to `gh run download` with `--dry-run` support.

#### Scenario: Dry run prints gh run download argv
- **WHEN** `devops gh run download 1 -n artifact -p *.log -D out --dry-run` runs
- **THEN** it exits 0 and prints the planned `gh run download 1 --name artifact --pattern *.log --dir out` argv

### Requirement: Usage hints guide removed run list options
`src/devops_cli/core/usage_hints.yaml` SHALL define hints on `gh run list` mapping `-n` to `-L` and `--format` to `--json`.

#### Scenario: Hint lookup returns replacement flags
- **WHEN** tests read hints for `("gh run list", "-n")` and `("gh run list", "--format")`
- **THEN** the hints name `-L` and `--json`
