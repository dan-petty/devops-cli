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
