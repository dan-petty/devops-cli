# Spec Delta

## ADDED Requirements

### Requirement: The line of a failed hook run names each failed hook
When `pre-commit` reports a failed hook, the agent log line SHALL name each failed hook as `<hook id> [<exit code>]`. A hook that failed only because it changed files SHALL have `files modified` in place of the exit code. The names and codes SHALL come only from the lines directly below a `Failed` status line in the full output, before the cut for the agent. The line SHALL hold no other text of the output.

#### Scenario: Two failed hooks and one passed hook
- **WHEN** a hook run fails and its output holds two failed hooks and one passed hook
- **THEN** the line names the two failed hook ids with their exit codes, omits the passed hook, and holds no other text of the output

#### Scenario: A long output
- **WHEN** the first failed hook prints more than 3000 characters and a second hook fails
- **THEN** the line names both hooks, and the agent gets only the last 3000 characters of the output

#### Scenario: A hook that only changed files
- **WHEN** `hook-modified` fails only because it changed files, and its output starts with `- exit code: 2`
- **THEN** the line names `hook-modified [files modified]`

#### Scenario: Hook output that looks like metadata
- **WHEN** the output of a failed hook holds a `- hook id:` line and an `- exit code:` line
- **THEN** the line takes no name and no exit code from them

### Requirement: The line of a passing hook run names no hook
A hook run with the exit status 0 SHALL write `agent: the hooks of the stage <stage> exited 0` with no hook list, whatever its output holds.

#### Scenario: Passing hook run
- **WHEN** a hook run ends with the exit status 0 and its output holds the text of a failed hook
- **THEN** the line is `agent: the hooks of the stage <stage> exited 0`

### Requirement: The hook list keeps the class of a stop
The failure classifier SHALL give the log line of a failed `check-merge-conflict` hook the class `lint`, and the log line of a failed `mypy` hook the class `types`.

#### Scenario: The hook that finds conflict markers
- **WHEN** the classifier reads the log line of a run in which only the hook `check-merge-conflict` failed
- **THEN** the class is `lint`

#### Scenario: The type checker
- **WHEN** the classifier reads the log line of a run in which only the hook `mypy` failed
- **THEN** the class is `types`

### Requirement: The repair request names the default branch hook configuration
The repair request SHALL state that the gate reads `.pre-commit-config.yaml` from the default branch. It SHALL state that an edit of that file in the checkout does not repair the failure, unless a hook reports an error in that file.

#### Scenario: Repair request names default branch configuration
- **WHEN** a hook fails and the agent gets a repair request
- **THEN** the request names `.pre-commit-config.yaml` and the default branch, and states that an edit of the file does not repair the failure, unless a hook reports an error in that file

### Requirement: The repair request names the untracked file cause
The repair request SHALL state that `git reset --hard` does not remove an untracked file. It SHALL name `root-untracked-files`. When a hook names an untracked file, it SHALL tell the agent to commit the file if it belongs to the task, else to remove it.

#### Scenario: Repair request names the untracked file
- **WHEN** a hook fails and the agent gets a repair request
- **THEN** the request states that `git reset --hard` does not remove an untracked file, names `root-untracked-files`, and tells the agent to commit the file if it belongs to the task, else to remove it
