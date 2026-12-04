## MODIFIED Requirements

### Requirement: The agent phase hands over only what publish reads
The agent phase SHALL write the patch of the change folder from the base and a `StageOutcome`. `StageOutcome` SHALL hold the end and fixed count fields, and no text of the model. The end SHALL be `unverified` after `CompletionUnverifiedEvent`, else `ended`, `timeout`, `provider`, `spend_limit`, `ci_infra` or `setup`.

#### Scenario: A script that writes a plan file
- **WHEN** a stub agent writes a plan file with a script that no edit pattern matches, and ends
- **THEN** the outcome holds the end `ended`, and the patch holds the file

### Requirement: Publish checks the plan files in its one push
`publish` SHALL push once: the writer SHALL call `publish_patch`, with the checks in `before_push`. The checks SHALL refuse a secret and a `created` date that is not the date of `prepare`. They SHALL run `openspec validate --strict` on the new tree.

#### Scenario: An ended outcome with a refused folder
- **WHEN** the outcome holds the end `ended` and `openspec validate --strict` refuses the change folder of the new tree
- **THEN** `publish` records `plan_defect`, exits 1 and pushes no branch


## REMOVED Requirements

### Requirement: The stage agent is stock Coder with the three checks
**Reason**: The stage agent has one check, `openspec validate <change> --strict`.
**Migration**: The requirement "The stage agent is stock Coder with the one check" replaces it.

### Requirement: Coder prompt names the snapshot files
**Reason**: The prompt is neutral and names no path of this repository. The task text names the folder of the GitHub snapshot.
**Migration**: The requirement "The stage prompt is neutral" replaces it.

### Requirement: The default phase runs the stage Job in one process
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: Publish cleans each text before the writer of phase all
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: The same plan gives the same publish in both forms
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: Phase all keeps the live reads
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: Publish classes the findings of its checks
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.

### Requirement: Publish builds the texts of the plan with the stage functions
**Reason**: The stage Job has no planner, no gate and no model review of a plan (#8039). Its one plan check is `openspec validate --strict`, which the agent and `publish` run.
**Migration**: None. The requirement "The one plan check is openspec validate" of `roadmap-stage/phases` covers the plan check.


## ADDED Requirements

### Requirement: The stage agent is stock Coder with the one check
The stage agent SHALL be one pydantic-ai `Agent` with `LocalWorkspace` at the clone. It SHALL hold `Coder` with `repo_context=False`, no `delegate_task` and its stock shell. `RequireVerification` SHALL have `exempt_paths=()` and one pattern, the command `openspec validate <change> --strict`. The run SHALL have no request limit.

#### Scenario: The capability list
- **WHEN** a test builds the stage agent with a clone and a stub model
- **THEN** the capabilities hold `LocalWorkspace`, `Coder` and `RequireVerification` with the one pattern, and each tool is a tool of the harness

### Requirement: The stage prompt is neutral
The stage prompt SHALL name no devops-cli command, path or module, and SHALL read correctly for a repository with another layout. It SHALL name `AGENTS.md`, `README.md` and `CONTRIBUTING.md`, SHALL tell the agent to run the setup commands that they name before the work starts, and SHALL state that a repository with no setup command is not an error. It SHALL tell the agent that an INFO line of `openspec validate --strict` is a fault.

#### Scenario: The prompt text
- **WHEN** a test reads the stage prompt files
- **THEN** the files hold no `uv run devops`, no `src/devops_cli` and no `devops_cli` module name, and they name the three documents and the INFO rule

### Requirement: The agent phase prepares the workspace
Before the first model request, the agent phase SHALL check that the checkout is on the issue branch and that `pre-commit --version` exits 0. When the checkout holds `.pre-commit-config.yaml`, it SHALL install the hooks with `pre-commit install --install-hooks` from the trusted copy of the configuration, in the environment of the agent shell.

#### Scenario: A clean clone
- **WHEN** a test runs the workspace setup on a clean clone of a fake remote
- **THEN** the checkout is on the issue branch at the base commit, `pre-commit --version` is recorded, and the install runs in the same `HOME`, `PATH` and `PRE_COMMIT_HOME` as the agent shell

#### Scenario: A wrong branch
- **WHEN** a test runs the workspace setup on a checkout of another branch
- **THEN** the phase ends before any model request

### Requirement: A fault of the setup ends the phase as an infrastructure fault
A missing `pre-commit`, a wrong branch and a failed hook install SHALL end the agent phase as `setup` before any model request. `publish` SHALL record a `setup` end with the class `ci_infra` and its wait, and SHALL NOT count it toward the plan defect limit. A `ci_infra` end of the agent run SHALL count as before.

#### Scenario: A missing pre-commit
- **WHEN** a test runs the workspace setup with no `pre-commit` on the path
- **THEN** the phase ends as `setup` before any model request

#### Scenario: A setup end at the limit
- **WHEN** the outcome holds the end `setup` on the third run on one body, with the limit 3
- **THEN** `publish` records `ci_infra`, the item stays out of New and the count of plan defects does not change

### Requirement: A missing Makefile or make target warns
The agent phase SHALL log the `repository_warnings` text for a repository with no Makefile or with no `install`, `lint`, `test` or `build` target, SHALL give the text to the agent in the task, and SHALL NOT fail the run for it.

#### Scenario: A repository with no Makefile
- **WHEN** a test runs the workspace setup on a checkout with no Makefile
- **THEN** the log holds the warning, the task text holds it, and the run continues with exit 0

### Requirement: The one plan check is openspec validate
The stage job SHALL check a plan with `openspec validate <change> --strict` and with the path, file mode, UTF-8, secret, date, link and workflow refusals of publish, and with no other plan-shape check. An INFO finding of the tool SHALL count as a refusal. The plan pull request title SHALL be `docs(spec): plan #N <summary>` and its body SHALL hold `Plans #N` and `Change: <folder>` with no closing keyword.

#### Scenario: A neutral plan
- **WHEN** a test publishes a plan with a delta, a proposal and tasks that run `make test`, with no `design.md` and no `Reads` or `Changes` lines
- **THEN** publish accepts the plan, pushes the branch with the lease, and the recorded commands hold the branch check, `pre-commit --version` and `openspec validate --strict` and no other plan check

#### Scenario: An INFO-only finding
- **WHEN** a test publishes a plan for which the tool exits 0 and prints an INFO line
- **THEN** publish refuses the plan

### Requirement: Plan readers accept any plan that passes openspec validate
The implement job, the review step, the held check and `implement_parallel` SHALL NOT reject a plan for the shape of its `verify` commands, for a missing `design.md` or for a missing `Reads` or `Changes` line. A plan with no `Changes` line SHALL have an empty change set and SHALL run alone.

#### Scenario: A plan with repository-native commands
- **WHEN** a test gives the implement judge a change whose tasks run `make test`, with no `design.md`
- **THEN** the judge accepts the change and names no plan-shape error

### Requirement: Publish classes the findings by tool and network faults
`publish` SHALL end as `ci_infra` only a fixed list. The list holds a missing tool, and a network or GitHub error. Each other finding SHALL end as `plan_defect`.

#### Scenario: A missing tool
- **WHEN** the `openspec` binary is not on `PATH` and the plan files pass each other rule
- **THEN** `publish` records `ci_infra`, pushes no branch and exits 75

#### Scenario: A plan that openspec refuses
- **WHEN** `openspec validate --strict` finds a problem in the plan files
- **THEN** `publish` records `plan_defect`, exits 1 and pushes no branch

### Requirement: Publish builds the fixed texts of the plan
`publish` SHALL build the title and the body of the plan pull request from the issue title with `stage_candidate.py`. The title SHALL be `docs(spec): plan #<issue> <summary>` and the body SHALL start with `Plans #<issue>`. The body SHALL hold no closing keyword.

#### Scenario: A plan pull request
- **WHEN** `publish` plans issue 12 whose title is `fix: stop the drop`
- **THEN** the title of the pull request is `docs(spec): plan #12 stop the drop`, and its body starts with `Plans #12` and holds no closing keyword
