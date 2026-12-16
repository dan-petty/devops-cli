## MODIFIED Requirements

### Requirement: Converge command applies only a checked plan with allowed resource types
The command SHALL run in order: rule move to `quality`, `tofu init`, `tofu plan -out`, counts check, ruleset snapshot, `tofu apply`, ruleset snapshot check, and drift check. Apply SHALL start only with 0 deletes, 0 replaces, and `create`/`update` only on `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES` (`github_repository`, `github_repository_environment`, `github_repository_ruleset`, `github_repository_vulnerability_alerts`, `github_workflow_repository_permissions`).

#### Scenario: An agent converges the root from a clean main
- **WHEN** an agent runs `devops tf converge tf/github/dan-petty` on a clean checkout of `main` at `origin/main`, and the plan holds only imports
- **THEN** the run creates `quality` before it writes `main` for each repository whose `main` holds a moved rule, runs `init`, `plan`, `show`, `apply` of the plan file of the plan step and the drift check in that order, and exits 0

#### Scenario: Required checks of a second repository
- **WHEN** the saved plan of `tf/github/dan-petty` updates one `github_repository_ruleset` resource of a repository other than `danielpetty.com`, and changes nothing else
- **THEN** the command runs `tofu apply` with the saved plan file and prints no refusal

#### Scenario: Plan with one repository create
- **WHEN** the saved plan holds one `create` change on a `github_repository` resource and no other change
- **THEN** the command runs `tofu apply` with the saved plan file and prints no refusal

#### Scenario: Plan with a vulnerability alerts update
- **WHEN** the saved plan holds one `update` or `create` change on a `github_repository_vulnerability_alerts` resource and no disallowed change
- **THEN** `refused_resources` returns no refusal, and a `delete` on `github_repository_vulnerability_alerts` remains refused

#### Scenario: The plan holds a delete, a replace, or another resource type
- **WHEN** the plan holds a `delete` action, a replace (`["delete", "create"]`), or a `create` or `update` change on a resource type outside `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES`
- **THEN** the command exits 1 naming the refused resource addresses, and `tofu apply` does not run

#### Scenario: The text is no plan
- **WHEN** `tofu show -json` gives text with no `format_version` and no `resource_changes` or `planned_values`
- **THEN** the command exits 1 and does not count the text as zero changes

#### Scenario: A second run
- **WHEN** every repository already holds `quality` and a `main` with no moved rule
- **THEN** the move writes nothing to GitHub

### Requirement: Converge private root gates apply on second-agent saved-plan review
For `tf/github/dan-petty-private`, `devops tf converge` without `--plan-file` SHALL save the plan outside the checkout, check counts, print the planned changes and SHA-256, and stop without applying. With `--plan-file` and `--reviewed-sha256`, it SHALL snapshot updated rulesets, apply that plan, check the ruleset snapshots, and check drift only when the file's SHA-256 matches `--reviewed-sha256` and counts pass.

#### Scenario: First run plans and stops without applying
- **WHEN** an agent runs `devops tf converge tf/github/dan-petty-private` on a clean `dan-petty/homelab` checkout at `origin/main` without `--plan-file`
- **THEN** the command runs preflight, rule move, `tofu init`, `tofu plan -out`, `tofu show -json`, and counts check, prints the changes, saved plan path, and SHA-256, and stops without running `tofu apply`

#### Scenario: Second run refuses a plan whose SHA-256 differs from the reviewed digest
- **WHEN** an agent runs `devops tf converge tf/github/dan-petty-private --plan-file <path> --reviewed-sha256 <digest>` and the file's SHA-256 differs from `<digest>`
- **THEN** the command exits 1 before running `tofu apply`

#### Scenario: Second run applies a matching reviewed saved plan and verifies no drift
- **WHEN** an agent runs `devops tf converge tf/github/dan-petty-private --plan-file <path> --reviewed-sha256 <digest>` and the file's SHA-256 matches `<digest>` with allowed counts
- **THEN** the command runs `tofu init`, `tofu show -json`, counts check, ruleset snapshot, `tofu apply <path>`, ruleset snapshot check, and the drift check, and exits 0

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

- **WHEN** a test invokes `devops tf converge --help` and checks `converge.__doc__`, and
  `uv run devops docs check` runs
- **THEN** both name the ruleset snapshot step, and `docs/commands/tf.md` holds the updated help
  text

### Requirement: Check in the plain apply path

The plain apply path of `converge` SHALL run the ruleset snapshot before the apply and the check
after it, as the reviewed path does.

#### Scenario: The plain path applies a plan that updates one ruleset

- **WHEN** a test calls `converge` with no reviewed plan and a plan that updates one
  `github_repository_ruleset`
- **THEN** the run writes the before snapshot and reads the ruleset again after the apply
