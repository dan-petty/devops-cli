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

#### Scenario: The three phases in one process
- **WHEN** `--phase all` runs an item
- **THEN** the run starts no `pre-commit install`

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

### Requirement: Agent env sets the package index URL
The agent phase SHALL set the index URL of each configured package format in the environment of the agent subprocess from `roadmap.implement.python_index_url` uniformly across every repository, without adding repository-specific steps.

#### Scenario: The setting fills the agent env for every repository
- **WHEN** `environment(checkout, home)` runs for two different repository checkouts with `DEVOPS_CLI_ROADMAP_IMPLEMENT_PYTHON_INDEX_URL` set to a proxy URL
- **THEN** both returned environments hold `UV_INDEX_URL` equal to that proxy URL

#### Scenario: Invalid scheme is refused
- **WHEN** `RoadmapImplementConfig` receives a `python_index_url` using a non-HTTP scheme
- **THEN** configuration validation raises `ValueError`
