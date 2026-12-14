# Spec Delta

## Purpose

Report a ruleset field that `devops tf converge` changed in its apply and the reviewed plan did not
change, with the answer before the apply saved outside the checkout.

## ADDED Requirements

### Requirement: Snapshot of each updated ruleset before the apply

`devops tf converge` SHALL GET each `github_repository_ruleset` with an `update` action in the
saved plan before the apply, and SHALL write the answer to a file in the backup folder.

#### Scenario: A saved plan updates one ruleset

- **WHEN** a test calls `converge` with a saved plan that updates one `github_repository_ruleset`
  and a fake session
- **THEN** the run writes the ruleset GET answer to a file in the backup folder before the apply
  call, and reads the ruleset again after the apply

### Requirement: Report of a field that the plan did not change

`devops tf converge` SHALL stop with an error when a field of a snapshotted ruleset differs
between the GET before the apply and the GET after it, and the plan does not change that field.
The error SHALL name the repository, the ruleset, the field path, both values and the before
backup file.

#### Scenario: The apply turns on the extra-approval field

- **WHEN** the GET after the apply has
  `rules.pull_request.parameters.require_extra_approval_for_unattributed_changes` set to `true` and
  the plan has no change at that path
- **THEN** the run raises `TFConvergeError` that names the ruleset, that field path, both values
  and the backup file

### Requirement: No error for a field that the plan changes

`devops tf converge` MUST NOT stop when the plan `before` and `after` differ at the mapped path of
a changed ruleset field.

#### Scenario: The plan changes the approval count

- **WHEN** the plan changes `required_approving_review_count` from 0 to 1 and the GET after the
  apply shows 1
- **THEN** the run completes with no error

### Requirement: Alias for the names that differ

`devops tf converge` SHALL map the plan names that differ from the API names with a fixed alias
table: `required_check` to `required_status_checks`, `required_code_scanning` to `code_scanning`,
and `required_code_scanning_tool` to `code_scanning_tools`.

#### Scenario: The plan changes the required checks

- **WHEN** the plan changes `required_status_checks.required_check` and the GET after the apply
  shows the new `required_status_checks` parameter
- **THEN** the run completes with no error

### Requirement: No error for a field that GitHub writes

`devops tf converge` MUST ignore the ruleset field `updated_at` when it compares the two answers.

#### Scenario: Only the update time changes

- **WHEN** the GET before and the GET after the apply differ only in `updated_at`
- **THEN** the run completes with no error

### Requirement: No ruleset GET without a ruleset update

`devops tf converge` MUST send no ruleset GET when the saved plan updates no
`github_repository_ruleset`.

#### Scenario: The plan updates no ruleset

- **WHEN** a test calls the snapshot helper with a saved plan that holds no
  `github_repository_ruleset` with an `update` action and a fake session
- **THEN** the fake session recorded no request

### Requirement: Dry run lists the new GET requests

`plan_converge` SHALL list the ruleset listing GET and the by-ID GET before the apply and the
by-ID GET after it, with a condition that names the `github_repository_ruleset` updates of the
plan. `devops tf converge --dry-run` SHALL show them and send none.

#### Scenario: A dry run over a saved plan

- **WHEN** a test calls `plan_converge` with a plan file
- **THEN** the planned request list holds a `GET` whose path ends in `/rulesets/<id>` and whose
  condition names the `github_repository_ruleset` updates, and the fake session sent no request

### Requirement: Docs name the new step

The module docstring of `src/devops_cli/tf/converge.py` and the help of `devops tf converge` SHALL
name the ruleset snapshot step.

#### Scenario: The help text names the step

- **WHEN** a test reads the module docstring and the help text of `devops tf converge`
- **THEN** both name the ruleset snapshot step, and `uv run devops docs check` passes with the
  regenerated `docs/commands/tf.md`

### Requirement: Check in the plain apply path

The plain apply path of `converge` SHALL run the ruleset snapshot before the apply and the check
after it, as the reviewed path does.

#### Scenario: The plain path applies a plan that updates one ruleset

- **WHEN** a test calls `converge` with no reviewed plan and a plan that updates one
  `github_repository_ruleset`
- **THEN** the run writes the before snapshot and reads the ruleset again after the apply
