# Spec Delta

## MODIFIED Requirements

### Requirement: Tool call counter labels
The `devops_cli_roadmap_tool_calls_total` counter SHALL carry the labels `row`, `tool`, `toolset`, `outcome` and `error_class`. A call of the persistent `shell` tool SHALL also carry the label `command_class`, with the value that `command_class()` gives, after `redact_text` and the base name of a path, as `Shell command class` states. A call of another tool SHALL carry no `command_class` label. No argument and no output text SHALL be a label value.

#### Scenario: Counter label set
- **WHEN** A test builds the counter and reads its label names
- **THEN** The label names are `row`, `tool`, `toolset`, `outcome` and `error_class`.

#### Scenario: A failed pytest shell call
- **WHEN** `uv run pytest -n 4 tests/roadmap/test_roadmap_tool_error_classes.py -k command_class` runs a `shell` call of `pytest -q tests/secret_path` that exits with code 1
- **THEN** the counter holds one sample of value 1 with the labels `row="implement"`, `tool="shell"`, `outcome="error"`, `error_class="exit_nonzero"` and `command_class="pytest"`, and no label holds `secret_path`

#### Scenario: Another tool carries no command class
- **WHEN** the same test runs a call of a tool other than `shell`
- **THEN** the samples of that tool hold the labels `row`, `tool`, `toolset`, `outcome` and `error_class` and no `command_class`

### Requirement: Shell command class
Each `shell` tool call SHALL record a command class: the name of the first simple command that is not `cd`, or the command after `uv run`, when the name is in the fixed list `SHELL_COMMAND_CLASSES`, else `other`. A command that holds only `cd` SHALL give `cd`. The class SHALL be the span attribute `shell.command_class` and the label `command_class` of `devops_cli_roadmap_shell_calls_total`, with the labels `row`, `toolset` and `error_class`. No argument or output text SHALL be recorded.

#### Scenario: A known command
- **WHEN** a shell call runs `pytest -x tests/secret_path` and exits with 1
- **THEN** the counter has one count with `command_class` `pytest` and `error_class` `exit_nonzero`, and no label or attribute holds `secret_path`

#### Scenario: An unknown command
- **WHEN** a shell call runs a command that is not in the list
- **THEN** the class is `other`

#### Scenario: cd then pytest
- **WHEN** a test calls `command_class("cd /work/repo && pytest -q tests/x.py")`
- **THEN** the result is `pytest`

#### Scenario: cd then git status after a semicolon
- **WHEN** a test calls `command_class("cd /work/repo; git status")`
- **THEN** the result is `git`

#### Scenario: uv run pytest
- **WHEN** a test calls `command_class("cd /work/repo && uv run pytest -q")` and `command_class("uv run pytest -q")`
- **THEN** both results are `pytest`

#### Scenario: uv run with an option after run
- **WHEN** a test calls `command_class("uv run --no-sync pytest -q")`
- **THEN** the result is `uv`

#### Scenario: Standalone cd and uv
- **WHEN** a test calls `command_class("cd /work/repo")` and `command_class("uv sync")`
- **THEN** the results are `cd` and `uv`

#### Scenario: A path command keeps no argument
- **WHEN** a test calls `command_class("cd /work/repo && ./tool tests/secret_path")`
- **THEN** the result is `other` and the result holds no `secret_path`

## ADDED Requirements

### Requirement: Command class on a parse error
When the Bash parser finds an error in the command of a `shell` tool call, the command class SHALL be the first word of the command, after `redact_text` and the strip of any leading `NAME=value` word, when it is in the fixed list `SHELL_COMMAND_CLASSES`, else `other`.

#### Scenario: Malformed command falls back to the first word
- **WHEN** a test calls `command_class('uv run pytest -q "unterminated')`
- **THEN** the result is `uv` and the call raises no exception
