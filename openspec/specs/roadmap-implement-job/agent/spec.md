# roadmap-implement-job/agent Specification

## Purpose

The one agent run of the implement job and of the model fix of the fix-checks job: the checkout, the warnings, the git hooks, the agent, and the hooks that check its commits.

## Requirements

### Requirement: One agent run does the task in the checkout of the issue branch
The agent phase of the implement and fix-checks jobs SHALL run one stock `Coder` of pydantic-ai-harness (autonomy `max`, repository context, skills of `.agents/skills`) in a checkout of the issue branch, under the limits `roadmap.implement.max_requests` and `max_tool_calls`. The task SHALL name the OpenSpec change, or the failed check with the end of its log, and give the item as data. The Job SHALL run no `devops` command and no verification command of a plan in the repository.

#### Scenario: A run that reaches a usage limit
- **WHEN** the run reaches a usage limit
- **THEN** the run stops with the class `limit_reached` and publishes nothing

#### Scenario: One line for each tool call
- **WHEN** the agent calls a tool
- **THEN** the Job log holds one line with the number of the call, the tool and the outcome, and no argument

### Requirement: The prompt is neutral to the project
The instructions of the run SHALL name no command, path or module of devops-cli and no tool of a language. They SHALL tell the agent to read the documents of the repository, to run the setup commands that they name, to do the task, to test it with the commands of the repository, to tick the tasks and archive the change with `openspec archive <change> --yes` when all work is done, to commit, and not to push.

#### Scenario: A repository with another layout
- **WHEN** the job takes an item of a repository that is not devops-cli
- **THEN** the task and the instructions of the run name no `devops` command

### Requirement: The run warns about what the repository lacks and goes on
The run SHALL warn when the default branch has no `.pre-commit-config.yaml`, when the checkout has no `Makefile`, or when the `Makefile` lacks the target `install`, `lint`, `test` or `build`. Each warning SHALL go to the log, to the task of the agent and to the comment on the pull request. A warning SHALL stop nothing.

#### Scenario: A repository without hooks or make targets
- **WHEN** a run starts in a repository with no hook configuration and a `Makefile` with the target `test` only
- **THEN** the run goes on, and its warnings name the configuration and the missing targets

### Requirement: Only a process with no GitHub credential installs the git hooks
The run SHALL run `pre-commit install --install-hooks`, with no list of hook types, only in the agent phase of a runner Job, which holds no GitHub credential, so the hook types of the repository apply. A process that holds a GitHub credential SHALL install no hook and SHALL run no hook of the checkout configuration. A failed install SHALL stop the item before the first model request.

#### Scenario: The agent phase
- **WHEN** the agent phase runs with a hook configuration
- **THEN** it runs `pre-commit install --install-hooks` before the first model request

### Requirement: The hooks of the default branch check the committed work
A change that no commit holds SHALL get one follow-up turn. Then the `pre-commit` and `pre-push` stages SHALL run from the base to `HEAD` with the `.pre-commit-config.yaml` of the default branch, never the file of the checkout. A failed hook SHALL go back into the same conversation, at most `roadmap.implement.repair_rounds` times. A run with no commit past the base SHALL end with the last message of the agent. Only committed work SHALL leave the run.

#### Scenario: A branch that turns the hooks off
- **WHEN** the agent commits an empty hook configuration
- **THEN** the hooks run with the configuration of the default branch

#### Scenario: A failed hook
- **WHEN** a hook fails and a repair round is left
- **THEN** the agent gets the output in the same conversation, and the hooks run again

#### Scenario: The rounds are spent
- **WHEN** a hook fails after the last repair round
- **THEN** the run ends with the name of the check, the class of the failure and the end of its output

#### Scenario: No commit
- **WHEN** the agent ends with no commit past the base
- **THEN** the run ends with its last message, and nothing is published

### Requirement: Task instructs revising stale change folders
When `AgentInput.plan_older` is true, `_task` SHALL append a revise instruction telling the agent that the item text changed after the plan, to update the change folder before implementing, and to report what changed.

#### Scenario: Marked vs unmarked agent task
- **WHEN** `_task` builds prompts for a marked run (`plan_older=True`) and an unmarked run (`plan_older=False`)
- **THEN** only the marked run includes the revise instruction after `agent_task_implement`

### Requirement: Agent env names no package index
The environment of the agent subprocess SHALL name no package index and no insecure index host, so the setup commands of a repository read the index that its lock file names.

#### Scenario: The values of the runner CronJob
- **WHEN** `environment(checkout, home)` runs with the plain values of the `agent` container of `k8s/devops/runner-sizes/base/cronjob-runner.yaml`
- **THEN** the returned environment holds no variable whose name contains `INDEX`, and no `UV_INSECURE_HOST`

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

### Requirement: The agent runner reports spend when an unexpected error ends a run after a model call
When an error that `_Conversation.turn` does not handle ends the run after at least one completed
model request, `run_agent` SHALL return an `AgentReport` with the `spend`, the reason, the class name
in `error`, the warnings and the tool statistics. The class SHALL be `refused_tool` for
a `SecurityError`, else the class that `classify_failure` gives to the text. An error that is no
`DevOpsCLIError` and no `TimeoutExpired` SHALL leave its masked traceback in one ERROR line of the
pod log.

#### Scenario: Unexpected error after one model call
- **WHEN** a model of `run_agent` answers one tool call and raises `RuntimeError` on its next request
- **THEN** `run_agent` returns a report with a non-empty `reason`, `failure` equal to
  `FailureClass.CI_INFRA`, `error` equal to `RuntimeError`, and `spend` with the input and output
  tokens of the answered call
- **AND** the log of the pod holds one ERROR line with the masked traceback of the error

#### Scenario: Error of the checkout after the model call
- **WHEN** the model answers one turn and a git call of the run after that turn raises
  `GitOperationError`
- **THEN** `run_agent` returns a report with the spend of that turn, `error` equal to
  `GitOperationError` and the class of its text, and the log holds no traceback

#### Scenario: A command that the process runner refuses after a model call
- **WHEN** the model answers one turn and a hook run after that turn raises `SecurityError`
- **THEN** the report holds the class `refused_tool`, and the item keeps `implement.failure` equal to
  `refused_tool`

### Requirement: An unexpected error before the first model call raises from the agent runner
When an unexpected error ends the run before any model request completed, `run_agent` SHALL raise
that error and SHALL return no report. For an error that the agent phase does not handle, that phase
SHALL then write no `outcome.json`, so the Job keeps no result and no spend.

#### Scenario: Unexpected error before the first model call
- **WHEN** a model of `run_agent` raises `RuntimeError` on its first request
- **THEN** `run_agent` raises `RuntimeError`

### Requirement: A refused key and a stop of the Service still raise after a model call
After a model request completed, `run_agent` SHALL raise `AICredentialsError`,
`GitHubUnauthenticatedError` and `ServiceStoppingError` as it does now, and SHALL return no report
for them.

#### Scenario: A refused key after one model call
- **WHEN** a model answers one tool call and the next request makes the model refuse the key
- **THEN** `run_agent` raises `AICredentialsError`
