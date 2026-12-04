# openspec-check Specification

## Purpose
`devops openspec check` runs the OpenSpec gate over a checkout and reports each problem that it finds. In a dry run it lists the `openspec` commands of the gate and runs none of them.

## Requirements

### Requirement: Dry run lists the gate commands

In a dry run, `devops openspec check` SHALL start no process and read no output of a planned process. It SHALL print the `openspec` commands of the gate in the order that the gate runs them, each with the variables that the run sets, and a scratch directory as a named placeholder. It SHALL name the command that runs once for each active change. It SHALL then say that it would run the gate, and exit 0.

#### Scenario: check_in_dry_run_lists_the_commands

- **WHEN** `devops openspec check` runs with `DEVOPS_CLI_DRY_RUN=1` on a tree with no change and no spec
- **THEN** the exit code is 0, the output lists the planned `openspec` commands and then says that the gate would run, the output holds no `not JSON` text, and the process runner starts no process

#### Scenario: the_plan_is_the_commands_the_gate_runs

- **WHEN** the plan is compared with the commands that the gate runs over a tree with no change and no spec
- **THEN** the plan lists the same commands in the same order, and then the `show` command that runs once for each active change

### Requirement: Each run takes a scratch home
Each `openspec` run of `devops openspec check` SHALL set `XDG_CONFIG_HOME` and `HOME` to the one scratch directory of the gate, so that OpenSpec reads no profile of the person and writes no file under the home of the person.

#### Scenario: every_run_takes_its_configuration_directory_as_its_home
- **WHEN** the gate runs over a tree with no change and no spec, and `HOME` names the home of the person
- **THEN** every `openspec` run has one `HOME`, which is its `XDG_CONFIG_HOME` and not the home of the person

### Requirement: The gate runs the OpenSpec that npm installed in the checkout
`devops openspec check`, `devops openspec regenerate`, `devops openspec archive`, `devops openspec new` and `devops roadmap plan-check` SHALL run `node_modules/.bin/openspec` of the checkout when that file exists, in place of the `openspec` on PATH, and the version error of `regenerate` SHALL name its path. With no such file, they SHALL run the `openspec` on PATH.

#### Scenario: The project install runs with no openspec on PATH
- **WHEN** the checkout holds `node_modules/.bin/openspec` and PATH resolves no `openspec`
- **THEN** `check_openspec` passes the tree, and each `openspec` run started `node_modules/.bin/openspec` of the checkout

#### Scenario: The version problem names the project install
- **WHEN** the checkout holds `node_modules/.bin/openspec`, PATH resolves another `openspec`, the binary prints `1.14.3` and `devops openspec regenerate` runs
- **THEN** the version error names the path of `node_modules/.bin/openspec` of the checkout and not the path on PATH

### Requirement: Modified requirement length
`devops openspec check` SHALL refuse each `MODIFIED` requirement of an active change whose text has more than `REQUIREMENT_MAX_CHARS` characters, reporting the requirement name, length, and limit before CLI validation runs.

#### Scenario: Long modified requirement
- **WHEN** the test scripts an active change with a `MODIFIED` requirement of 523 characters and runs `uv run devops openspec check`
- **THEN** the command exits 1 and prints the requirement name, its length `523`, and the limit `500`

### Requirement: Added requirement length
`devops openspec check` SHALL refuse each `ADDED` requirement of an active change whose text has more than `REQUIREMENT_MAX_CHARS` characters, reporting the requirement name, length, and limit before CLI validation runs.

#### Scenario: Long added requirement
- **WHEN** the test scripts an active change with an `ADDED` requirement of 523 characters and runs `uv run devops openspec check`
- **THEN** the command exits 1 and prints the requirement name, its length `523`, and the limit `500`

### Requirement: One copy of the rule
The OpenSpec gate MUST use `REQUIREMENT_MAX_CHARS` and the requirement length helper from `src/devops_cli/roadmap/stage/stage_change.py`, with no second copy of either definition.

#### Scenario: Shared definition
- **WHEN** a test imports `REQUIREMENT_MAX_CHARS` and `requirement_length_problem` from `devops_cli.openspec.gate` and from `devops_cli.roadmap.stage.stage_change`
- **THEN** both names refer to the exact same objects and `devops_cli.openspec.gate` defines no requirement limit constant of its own

### Requirement: UTF-16 count
The OpenSpec gate SHALL measure requirement text length in UTF-16 code units, so each character outside the Basic Multilingual Plane counts as two code units.

#### Scenario: Surrogate pair
- **WHEN** an active change holds a `MODIFIED` requirement with 500 UTF-16 code units plus one astral character (encoded as a surrogate pair) and `uv run devops openspec check` runs
- **THEN** the command exits 1 and prints its UTF-16 length `502`

### Requirement: Openspec CI row
The `openspec` row of `devops ci` SHALL run `devops openspec check` and fail when an active change holds a long `ADDED` or `MODIFIED` requirement.

#### Scenario: CI row on a long requirement
- **WHEN** a test executes the `openspec` row via `devops ci --check --only openspec` with the row command routed to `devops openspec check` against a scripted change with a 523-character `MODIFIED` requirement
- **THEN** the row exits non-zero and prints the requirement name and length `523`

### Requirement: Archived changes out of scope
The OpenSpec gate SHALL inspect active changes only and MUST NOT fail on a long requirement under `openspec/changes/archive/`.

#### Scenario: Archived long requirement
- **WHEN** an archived change under `openspec/changes/archive/` holds a `MODIFIED` requirement of 523 characters and no active change holds a long requirement, and `uv run devops openspec check` runs
- **THEN** the command exits 0

### Requirement: Check reads the working checkout
`devops openspec check` SHALL validate the checkout that holds the current working directory, including a linked worktree of another repository below a workspace.

#### Scenario: Check from a linked worktree
- **WHEN** `devops openspec check` runs from a linked worktree holding an invalid active change below an outer workspace checkout
- **THEN** the command reports findings under the linked worktree and no finding from the outer workspace checkout

### Requirement: The gate leaves the version and the skills to their tools
`devops openspec check` SHALL start no `openspec --version` run and no `openspec update` run, and SHALL report no problem for the version of the binary or for the text of a generated skill.

#### Scenario: The skills of another release
- **WHEN** a committed skill holds other text than the binary writes, and `check_openspec` runs
- **THEN** the gate reports no problem and starts no `openspec update`

#### Scenario: A version other than the pin
- **WHEN** the binary prints `1.14.3`, the tree has no `package-lock.json`, and `check_openspec` runs
- **THEN** the gate reports no problem and starts no `openspec --version` run

### Requirement: A release image that the requirement omits
`devops openspec check` SHALL read the matrix of the job `image` of `.github/workflows/publish.yml` and the statement of the requirement `One build per image` of `openspec/specs/release-images/spec.md`, and SHALL report each image of the matrix that the statement does not name, with the requirement and the workflow. A checkout without either file SHALL report no finding of this check.

#### Scenario: The gate names the image that the requirement omits
- **WHEN** `devops openspec check` runs on a checkout whose requirement `One build per image` names `service`, `runner` and `mcp-server`, and whose matrix names those three and `uv-seed`
- **THEN** the run exits 1, and the finding names `uv-seed`, the requirement `One build per image` and `.github/workflows/publish.yml`

#### Scenario: The gate passes when the requirement names each image
- **WHEN** `devops openspec check` runs on a checkout whose requirement `One build per image` names the four images of the matrix
- **THEN** this check reports no finding, and the run exits 0 when no other check reports one
