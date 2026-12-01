## MODIFIED Requirements

### Requirement: A task group renders the tasks of its kind
A `behavior` group SHALL render `n.1` as its failing test, `n.2` as its implementation, and `n.3` as its documentation when `documentation` is set. An `other` group SHALL render `n.1` as its implementation with its `verify` or its `process`, and `n.2` as its documentation when `documentation` is set. A task with a command SHALL write it on a line `- Verification: ` under the task, as a code span that `step_files` reads. A group with no `documentation` SHALL render no documentation task.

#### Scenario: A deletion that keeps behavior
- **WHEN** an `other` group deletes a definition and its `verify` is a `git grep` that must print nothing
- **THEN** its first task names the deletion, the line under it holds the `git grep` and says "passes", and no task asks for a test or says "fails on the base"

#### Scenario: A manual check
- **WHEN** an `other` group has a `process`
- **THEN** its first task holds the steps of the process, and it has no `Verification:` line

#### Scenario: A behavior group
- **WHEN** a `behavior` group has a `test`
- **THEN** its first task is the test, and the line under it holds the `verify` command and says "fails on the base"

#### Scenario: The step reads the command
- **WHEN** the text that `group_text` writes for a group with a `verify` is parsed with `parse_task_groups`
- **THEN** `verification_commands` of the parsed group holds the `verify` of the group

#### Scenario: A group with documentation
- **WHEN** a group of a `devops-cli` repository has a `documentation` task and changes `src/devops_cli/commands/pr.py`
- **THEN** its last task holds the command that regenerates the documents, and its `Verification:` line holds `uv run devops ci docs`

### Requirement: A documentation task runs the regeneration step for a command change
A documentation task SHALL end with the command `uv run devops docs generate` only when the group changes a path under `src/devops_cli/commands/` or `src/devops_cli/lang/`. A documentation task of any other group SHALL hold the documentation text and no regeneration command.

#### Scenario: A group that changes a document only
- **WHEN** a group of a `devops-cli` repository has a `documentation` task and changes only `SECURITY.md`
- **THEN** its last task holds the documentation text with no regeneration command, and its `Verification:` line holds `uv run devops ci docs`

## ADDED Requirements

### Requirement: A plan names the documents check of the toolchain preset
Each writer of a plan SHALL write the `docs_verification` command of the toolchain preset that the default branch of the repository declares on the `Verification:` line of a documents task, and no such line when the preset declares none. The planner request, the inputs of the stage agent and the scaffold of the stage job SHALL hold the same command, or no command. A split of the implement job SHALL follow the same preset.

#### Scenario: A neutral repository
- **WHEN** the stage job plans a group with documentation for a repository with no `.devops/roadmap.toml`
- **THEN** the documents task has no `Verification:` line, no file of the plan names `uv run devops ci docs`, and the request has no `documents_check` key

#### Scenario: A devops-cli repository
- **WHEN** the repository declares the toolchain `devops-cli`
- **THEN** the `Verification:` line of the documents task holds `uv run devops ci docs`, and `documents_check` of the request holds the same command

#### Scenario: A split of a neutral plan
- **WHEN** the implement job splits a group of a `neutral` repository into a group with documentation
- **THEN** the new documents task names no `uv run devops ci docs`

### Requirement: The gates refuse an undeclared documents check
The form check SHALL refuse a `verify` command that is the documents check of a preset which the preset of the repository does not declare. A recheck from a base SHALL refuse such a command on each `Verification:` line of `tasks.md`.

#### Scenario: A verify command in a neutral repository
- **WHEN** a group of a plan for a `neutral` repository gives `uv run devops ci docs` as its `verify` command
- **THEN** the form check gives a problem that names the group and the command

#### Scenario: The same command in a devops-cli repository
- **WHEN** a group of a plan for a `devops-cli` repository gives `uv run devops ci docs` as its `verify` command
- **THEN** the form check gives no problem for it

#### Scenario: A documents task that the stage agent writes
- **WHEN** the stage agent hands over a plan for a `neutral` repository whose documents task holds the `Verification:` line `uv run devops ci docs`
- **THEN** `publish` refuses the plan with the class `plan_defect` and pushes no branch

### Requirement: The stage prompts name no fixed documents command
The prompt of the planner and the prompt of the stage agent SHALL name the key `documents_check` for the documents check, and SHALL say to name no documents check when the key has no command. Neither prompt SHALL give a fixed documents command.

#### Scenario: The prompts hold no fixed command
- **WHEN** a person runs `! git grep -F 'uv run devops ci docs' src/devops_cli/ai/tasks/`
- **THEN** the command exits 0
