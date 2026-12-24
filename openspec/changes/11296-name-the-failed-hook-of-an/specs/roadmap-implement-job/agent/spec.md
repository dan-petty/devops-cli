# Spec Delta

## ADDED Requirements

### Requirement: A failed hook run names each failed hook and its exit code
When a `pre-commit` run fails, the agent log line SHALL name each failed hook with its exit code,
taken from the `- hook id:` and `- exit code:` lines of the failed hook block that follows a
`Failed` status line, in the form `<hook id> (<exit code>)`. The line SHALL hold no other text of
the run output.

#### Scenario: Two failed hooks and one passed hook
- **WHEN** a hook run fails with output that holds two failed `- hook id:` entries with
  `- exit code:` lines and one passed hook
- **THEN** the printed `agent_hooks_ran` line names both failed hook ids with their exit codes,
  omits the passed hook, and holds no other hook output text

#### Scenario: Hook output holds metadata-like lines
- **WHEN** the output of a failed hook holds a `- hook id:` line and an `- exit code:` line
- **THEN** the printed `agent_hooks_ran` line names only the hooks of the blocks that follow a
  `Failed` status line, and holds no text of the hook output

### Requirement: A passing hook run keeps the existing line
A hook run that passes SHALL write the same agent log line as before this change, with no hook
list.

#### Scenario: Passing hook run
- **WHEN** a hook run passes and its output holds no failed `- hook id:` entry with an
  `- exit code:` line
- **THEN** the printed line is `agent: the hooks of the stage <stage> exited 0` with no hook list

### Requirement: The repair request names the default branch hook configuration
The repair request SHALL state that the gate reads `.pre-commit-config.yaml` from the default
branch, so an edit of that file in the checkout does not repair a failure.

#### Scenario: Repair request names default branch configuration
- **WHEN** a hook fails and the agent gets a repair request
- **THEN** the request names `.pre-commit-config.yaml` and the default branch and states that an
  edit of the file does not repair the failure

### Requirement: The repair request names the untracked file cause
The repair request SHALL state that `git reset --hard` keeps a file that no commit holds, name
`root-untracked-files`, and tell the agent to remove such a file when a hook names it.

#### Scenario: Repair request names untracked file removal
- **WHEN** a hook fails and the agent gets a repair request
- **THEN** the request names `root-untracked-files`, states that `git reset --hard` does not remove
  a file that no commit holds, and tells the agent to remove such a file when a hook names it
