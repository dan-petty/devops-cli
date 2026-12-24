# Spec Delta

## ADDED Requirements

### Requirement: The line of a failed hook run names each failed hook
When `pre-commit` reports a failed hook, the agent log line SHALL name each failed hook as `<hook id> (<exit code>)`. A hook that failed only because it changed files SHALL have `files modified` in place of the exit code. The names and codes SHALL come only from the lines directly below a `Failed` status line in the full output, before the cut for the agent. The line SHALL hold no other text of the output.

#### Scenario: Two failed hooks and one passed hook
- **WHEN** a hook run fails and its output holds two failed hooks and one passed hook
- **THEN** the line names the two failed hook ids with their exit codes, omits the passed hook, and holds no other text of the output

#### Scenario: A long output
- **WHEN** the first failed hook prints more than 3000 characters and a second hook fails
- **THEN** the line names both hooks, and the agent gets only the last 3000 characters of the output

#### Scenario: A hook that only changed files
- **WHEN** `hook-modified` fails only because it changed files, and its output starts with `- exit code: 2`
- **THEN** the line names `hook-modified (files modified)`

#### Scenario: Hook output that looks like metadata
- **WHEN** the output of a failed hook holds a `- hook id:` line and an `- exit code:` line
- **THEN** the line takes no name and no exit code from them

### Requirement: The line of a passing hook run names no hook
A hook run with the exit status 0 SHALL write `agent: the hooks of the stage <stage> exited 0` with no hook list, whatever its output holds.

#### Scenario: Passing hook run
- **WHEN** a hook run ends with the exit status 0 and its output holds the text of a failed hook
- **THEN** the line is `agent: the hooks of the stage <stage> exited 0`

### Requirement: The repair request names the default branch hook configuration
The repair request SHALL state that the gate reads `.pre-commit-config.yaml` from the default branch, so an edit in the checkout does not repair a failure.

#### Scenario: Repair request names default branch configuration
- **WHEN** a hook fails and the agent gets a repair request
- **THEN** the request names `.pre-commit-config.yaml` and the default branch, and states that an edit of the file does not repair the failure

### Requirement: The repair request names the untracked file cause
The repair request SHALL state that `git reset --hard` does not remove a file that no commit holds. It SHALL name `root-untracked-files`, and tell the agent to remove such a file when a hook names it.

#### Scenario: Repair request names untracked file removal
- **WHEN** a hook fails and the agent gets a repair request
- **THEN** the request names `git reset --hard` and `root-untracked-files`, and tells the agent to remove a file that no commit holds when a hook names it
