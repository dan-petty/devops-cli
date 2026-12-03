## MODIFIED Requirements

### Requirement: The stage Job takes a phase and a run folder
`devops roadmap stage --job-item <n> --confirm` SHALL take `--phase prepare|agent|publish` and `--work <folder>`, and SHALL need `--job-item`, `--confirm` and `--work`. The command SHALL refuse `--source` with `--phase agent` and with `--phase publish`. The command SHALL refuse a round with no `--job-item`.

#### Scenario: A phase with no run folder
- **WHEN** `devops roadmap stage --job-item 1 --confirm --phase agent` runs with no `--work`
- **THEN** the command exits 1, names `--work` and runs no phase

#### Scenario: A source for publish
- **WHEN** `devops roadmap stage --job-item 1 --confirm --phase publish --work <folder> --source <clone>` runs
- **THEN** the command exits 1, names `--source` and runs no phase

#### Scenario: The value all and a round
- **WHEN** `devops roadmap stage --phase all --job-item 1` runs, or `devops roadmap stage` runs with no `--job-item`
- **THEN** the command exits 2 as a usage error and runs no phase

## REMOVED Requirements

### Requirement: The stage agent is stock Coder with the three checks
**Reason**: The stage agent has one check, `openspec validate <change> --strict`.
**Migration**: The requirement "The stage agent is stock Coder with the one check" replaces it.

### Requirement: Publish counts only the ci_infra end of the agent toward the split limit
**Reason**: A `ci_infra` end of the agent is a fault of the checkout or of a tool, and a split of the item does not help it.
**Migration**: The requirement "Publish counts no end of the agent toward the split limit" replaces it.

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
Before the first model request, the agent phase SHALL check that the checkout is on the issue branch at the latest base commit and that `pre-commit --version` exits 0. When the checkout holds `.pre-commit-config.yaml`, it SHALL install the hooks with `pre-commit install --install-hooks` from the trusted copy of the configuration, in the environment of the agent shell.

#### Scenario: A clean clone
- **WHEN** a test runs the workspace setup on a clean clone of a fake remote
- **THEN** the checkout is on the issue branch at the base commit, `pre-commit --version` is recorded, and the install runs in the same `HOME`, `PATH` and `PRE_COMMIT_HOME` as the agent shell

#### Scenario: A wrong branch
- **WHEN** a test runs the workspace setup on a checkout of another branch
- **THEN** the phase ends before any model request

### Requirement: A missing pre-commit ends the phase as an infrastructure fault
A missing `pre-commit` SHALL end the agent phase as `ci_infra` before any model request, and the end SHALL NOT count toward the plan defect limit.

#### Scenario: A missing pre-commit
- **WHEN** a test runs the workspace setup with no `pre-commit` on the path
- **THEN** the phase ends as `ci_infra` before any model request and the end adds nothing to the count of the plan defect limit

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

### Requirement: Publish counts no end of the agent toward the split limit
`publish` SHALL record an end `provider`, `spend_limit` or `ci_infra` of the agent with its class and its wait, and SHALL NOT count it toward `roadmap.stage.plan_defect_limit`. `SPLIT_CLASSES` and `check_in` SHALL keep their behavior.

#### Scenario: A ci_infra end at the limit
- **WHEN** the outcome holds the end `ci_infra` on the third run on one body, with the limit 3
- **THEN** `publish` records `ci_infra`, the item stays out of New and the count of plan defects does not change
