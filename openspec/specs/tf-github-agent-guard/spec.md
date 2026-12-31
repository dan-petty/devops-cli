# tf-github-agent-guard Specification

## Purpose

Enforce agent access levels, GitHub core rate-limit floors, and read-only reader App tokens for OpenTofu stacks under `tf/github`.

## Requirements

### Requirement: Agent access level for tf/github stacks
`tf.stacks[].agent_access` SHALL accept only `plan` or `apply` and SHALL default to `plan` for every `tf/github` stack. Invalid values (such as `full`) SHALL raise a configuration error naming `tf.stacks[].agent_access`, `plan`, and `apply`. When `is_agent_caller()` reports an agent caller, `devops tf apply` and `devops tf destroy` SHALL exit 1 before invoking `tofu` unless `agent_access` is `apply`, while person sessions remain permitted at `plan`.

#### Scenario: Agent apply refused at plan level and allowed at apply level
- **WHEN** an agent caller invokes `devops tf apply` or `devops tf destroy` on a `tf/github` stack with default (`plan`) access
- **THEN** the command exits 1 naming `tf.stacks[].agent_access` with zero `tofu` calls, whereas `apply` level allows the run and a person caller passes at `plan` level

### Requirement: Pre-plan core budget floor
`devops tf plan` on a `tf/github` stack SHALL check `get_github_rate_limiter().get_quota("core")` against `DEFAULT_TF_GITHUB_CORE_BUDGET_FLOOR` (250) and exit 1 naming the remaining budget and floor without invoking `tofu` when valid quota is below 250.

#### Scenario: Budget floor refuses low-quota plans
- **WHEN** the local core quota ledger reports 249 remaining requests
- **THEN** `devops tf plan` exits 1 naming both 249 and 250 without invoking `tofu`

### Requirement: Reader App token and zero-request dry run
Non-dry-run agent plans on `tf/github` SHALL mint a read-only `devops-settings-reader` token from `tf.github_reader.app_id`, `tf.github_reader.installation_id`, and `tf.github_reader.private_key` without reading writer App credentials, exiting 1 naming all three keys when incomplete. `--dry-run` checks access and budget without starting `tofu`, reading credentials, or sending requests.

#### Scenario: Reader credentials protect agent plans without fallback
- **WHEN** reader credentials are configured for an agent plan
- **THEN** `tofu plan` receives the reader `GITHUB_TOKEN`, while incomplete reader credentials exit 1 with zero `tofu` calls and `--dry-run` sends zero requests

### Requirement: Converge command stops unless the checkout and the services are right

`devops tf converge <root>` SHALL allow only roots in `CONST_TF_CONVERGE_ROOTS` (`tf/github/dan-petty`, `tf/github/dan-petty-private`), from a checkout of the root's repository on branch `main` at `origin/main` with no change, no untracked file and no ignored file in the folder of the root, apart from `.terraform`. It SHALL exit 1 and name the failed condition before any write. A refused ignored file SHALL name two remedies: move the file, or use a new clone.

#### Scenario: A condition fails

- **WHEN** the checkout is on another branch, behind or ahead of `origin/main`, dirty, or the root is another folder
- **THEN** the command exits 1 naming the condition, and no request writes to GitHub and no `tofu` command runs

#### Scenario: The origin is not GitHub

- **WHEN** the origin of the checkout is a local path, another host, or another scheme than https and ssh, even when its path ends in `dan-petty/homelab`
- **THEN** the command exits 1, names the origin with no user or password, and writes nothing

#### Scenario: The fetch fails

- **WHEN** `git fetch origin main` exits with a code other than 0
- **THEN** the command exits 1 naming the failed fetch, because `origin/main` can be old, and writes nothing

#### Scenario: An ignored file is in the tree

- **WHEN** the tree holds an ignored file in the folder of the root and not under the folder `.terraform`, such as `tf/github/dan-petty/terraform.tfvars` or `tf/github/dan-petty/x.auto.tfvars`
- **THEN** the command exits 1 naming the file and the remedies to move the file and to use a new clone, because OpenTofu reads the file and it can change the plan

#### Scenario: An ignored file is outside the folder of the root

- **WHEN** the tree holds an ignored file outside the folder of the root, such as `.venv/.lock`, `.venv/.gitignore` or `.kube/config`, and holds no change, no untracked file and no ignored file in the folder of the root
- **THEN** the tree check passes, because OpenTofu reads no ignored file from outside the folder of the root

#### Scenario: The folder of the root holds the folder of tofu init

- **WHEN** the only ignored paths in the folder of the root are under `tf/github/dan-petty/.terraform`, and the checkout holds no change and no untracked file
- **THEN** the tree check passes, because the command makes this folder itself

#### Scenario: A change or an untracked file is outside the folder of the root

- **WHEN** a tracked file outside the folder of the root has a change, or an untracked file outside that folder is present
- **THEN** the command exits 1 naming the path, because the command runs on a clean checkout at the HEAD of `origin/main`

#### Scenario: A dry run

- **WHEN** a person or an agent runs `devops tf converge tf/github/dan-petty --dry-run` or `devops tf converge tf/github/dan-petty-private --dry-run`
- **THEN** the command checks the checkout with local git reads, prints the requests of a run, and makes no request and starts no `tofu` command

### Requirement: Converge move keeps each rule in force and can run again
The move SHALL create `quality` before it edits `main`, save the old `main` under the user data root before the first write, and stop before any write when an existing `quality` does not protect what `main` protects. A stop after the move SHALL leave it done and SHALL say so.

#### Scenario: An existing quality is not in force
- **WHEN** a `quality` exists with enforcement other than `active`, other conditions than `main`, a bypass actor, a missing moved rule, or a moved rule with other parameters
- **THEN** the command exits 1 naming the difference, and writes nothing to that repository

#### Scenario: A write fails half way
- **WHEN** the creation of `quality` succeeded and the edit of `main` failed, or the edit succeeded and the read back still shows a moved rule
- **THEN** each moved rule is in force in `main` or in `quality`, and the next run writes only the missing edit of `main`

#### Scenario: A later step stops the run
- **WHEN** `tofu init`, `tofu plan` or the counts check stops the run after the move
- **THEN** the message says that the move stays done, and the next run applies without a second write to a ruleset

#### Scenario: The backup is outside the checkout
- **WHEN** the command runs from inside a checkout of dan-petty/homelab
- **THEN** it saves the old `main` under the user data root, and the tree of the checkout stays clean for the next run

### Requirement: Converge command keeps the generic refusals
`devops tf apply`, `devops tf destroy` and `devops gh api` SHALL keep their refusal for an agent. The REST calls of the move SHALL use the GitHub session inside the converge command.

#### Scenario: The generic guards stay
- **WHEN** an agent runs `devops gh api` with `PUT repos/o/r/rulesets/1`, or `devops tf apply` on `tf/github/dan-petty`
- **THEN** each command refuses as before

### Requirement: Converge command applies only a checked plan with allowed resource types
The command SHALL run in order: rule move to `quality`, `tofu init`, `tofu plan -out`, counts check, ruleset snapshot, `tofu apply`, ruleset snapshot check, and drift check. Apply SHALL start only with 0 deletes, 0 replaces, and `create`/`update` only on `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES`.

#### Scenario: The allowed set
- **WHEN** a reader checks `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES`
- **THEN** it holds `github_actions_environment_variable`, `github_actions_variable`, `github_repository`, `github_repository_environment`, `github_repository_environment_deployment_policy`, `github_repository_ruleset`, `github_repository_vulnerability_alerts`, and `github_workflow_repository_permissions`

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

#### Scenario: Plan with an Actions variable update
- **WHEN** the saved plan holds one `update` change on a `github_actions_variable` resource and no other change
- **THEN** `refused_resources` returns no refusal, `counts.change` is 1, and the command runs `tofu apply` with the saved plan file

#### Scenario: Plan with an Actions variable delete
- **WHEN** the saved plan holds one `delete` change on a `github_actions_variable` resource
- **THEN** `refused_resources` returns `destroy <address>`, the command exits 1 naming the refused resource, and `tofu apply` does not run

#### Scenario: Plan creates the release environment resources
- **WHEN** the saved plan holds one `create` change on a `github_repository_environment_deployment_policy` resource and one `create` change on a `github_actions_environment_variable` resource, and no disallowed change
- **THEN** `refused_resources` returns no refusal, `counts.add` is 2, and the command runs `tofu apply` with the saved plan file

#### Scenario: Plan deletes or replaces a release environment resource
- **WHEN** the saved plan holds a `delete` or a replace (`["delete", "create"]`) on a `github_repository_environment_deployment_policy` resource or on a `github_actions_environment_variable` resource
- **THEN** `refused_resources` returns `destroy <address>`, the command exits 1 naming the refused resource, and `tofu apply` does not run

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

### Requirement: Optional repository field on tf.stacks entries
`TFStackConfig` in `tf.stacks` SHALL accept an optional `repo` (`owner/name`) field defaulting to `None`, while existing entries without `repo` continue to load unchanged, and `devops config get <key> --json` SHALL emit JSON objects for model list items.

#### Scenario: TFStackConfig loads with and without repo and serializes cleanly
- **WHEN** `tf.stacks` contains one entry with `repo` and another without `repo`
- **THEN** both entries load cleanly and `devops config get tf.stacks --json` returns valid JSON objects

### Requirement: Drift-check token propagation for tf/github plans
When `service.github_app.drift_check` is `true`, non-dry-run `tf/github` drift and plan runs SHALL mint an installation token from `service_github_app` scoped exclusively to `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` and pass it to `tofu` as `GITHUB_TOKEN`.

#### Scenario: Tofu receives Service App drift token instead of reader token
- **WHEN** `service.github_app.drift_check` is `true` during `devops tf drift` or `devops tf plan` on a `tf/github` stack
- **THEN** the minted installation token requests `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS` only, without touching `devops-settings-reader`, and `tofu` receives it in `GITHUB_TOKEN`

### Requirement: Converge plan list labels only real imports
The plan list that `devops tf converge` prints for the saved-plan review SHALL label an address `import` only when its change has `importing` set. It SHALL name the import with the create or update of the same change (`import, update`). It SHALL print no line for a `no-op` or `read` change with no import. The labels `create`, `update`, `destroy` and `replace` SHALL NOT change. Each other action SHALL get a line with its own name as the label, such as `forget`.

#### Scenario: No-op resources and a data source
- **WHEN** the saved plan of the private root holds 1 `no-op` change with `importing`, 2 `no-op` changes and 1 data source `read`
- **THEN** the plan list holds exactly 1 line, `import: <address of the import>`, and `PlanCounts.imports` is 1

#### Scenario: An import that also updates
- **WHEN** the saved plan of the private root holds 1 `update` change with `importing` and 1 `no-op` change
- **THEN** the plan list holds exactly 1 line, `import, update: <address of the import>`

#### Scenario: A forget action
- **WHEN** the saved plan holds 1 `forget` change of a `removed` block and 1 `no-op` change
- **THEN** the plan list holds exactly 1 line, `forget: <address of the change>`

### Requirement: Converge drift check counts drift by the rule of tf drift
The drift check of `devops tf converge` after the apply SHALL use the exit-code rule of `devops tf drift` (`drift_exit_code`). It SHALL stop on a plan error, a failed or unknown check, a counted `resource_drift` entry or an output change that is not `no-op`. It SHALL NOT stop on an ignored `resource_drift` entry or on the exit code `2` of `tofu plan` alone. It SHALL print each ignored entry, and its error SHALL name the changed attributes of each counted entry.

#### Scenario: Only etag changed after the apply
- **WHEN** the refresh plan of the drift check exits `2`. Its saved plan holds only `github_repository_ruleset` entries of `registry.opentofu.org/integrations/github` whose only changed attribute is `etag`
- **THEN** the run applies the plan and finishes with no error

#### Scenario: A counted entry after the apply
- **WHEN** the saved plan of the drift check holds a `github_repository_ruleset` entry whose `etag` and `enforcement` changed
- **THEN** the run stops at step `drift`, and the error names `enforcement`

#### Scenario: An output change after the apply
- **WHEN** the saved plan of the drift check holds an `etag`-only entry of integrations/github and an output change `ids` with the action `update`
- **THEN** the run stops at step `drift`, and the error names `ids`

### Requirement: Mirror verbs use the shared agent access guard
`devops tf` SHALL route `import`, `state`, `show`, `force-unlock`, and `output` through `prepare_tf_stack_run`. On a stack with `agent_access: plan`, an agent caller SHALL be limited to `plan`, `show` (without `-json` or `-show-sensitive`), `output` (redacted), `state list`, and `state show`; every other action SHALL exit 1 naming `tf.stacks[].agent_access` without starting `tofu`.

#### Scenario: Agent state rm, import, and force-unlock are refused on a plan stack
- **WHEN** an agent caller runs `devops tf state <dir> rm <addr>`, `devops tf import <dir> <addr> <id>`, or `devops tf force-unlock <dir> <id>` on a `plan`-level `tf/github` stack
- **THEN** each command exits 1 naming `tf.stacks[].agent_access` and starts no `tofu` process

### Requirement: Agent sensitive OpenTofu reads are refused and outputs redacted
On every stack, an agent caller SHALL be refused with a message naming the flag or subcommand and `AGENTS.md` when running `state pull`, `show -json`, `-show-sensitive`, or `output --raw` on a sensitive output, without starting the sensitive `tofu` call. `devops tf output` (and MCP `tf_output`) SHALL replace sensitive values with `(sensitive value)` for agent callers while keeping full values for person callers.

#### Scenario: Agent sensitive reads fail closed and output redacts sensitive values
- **WHEN** an agent caller runs `devops tf show <dir> -json`, `devops tf state <dir> pull`, `devops tf plan <dir> -show-sensitive`, or `devops tf output <dir> --raw <secret>` on an `apply` stack, and runs `devops tf output <dir> --json` on mixed sensitive and plain outputs
- **THEN** the sensitive-read commands exit 1 naming the flag or subcommand and `AGENTS.md` without starting the sensitive `tofu` call, and `devops tf output` replaces the sensitive value with `(sensitive value)`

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
plan. `devops tf converge --dry-run <directory>` SHALL show them and send none.

#### Scenario: A dry run over a saved plan

- **WHEN** a test calls `plan_converge` with a plan file
- **THEN** the planned request list holds a `GET` whose path ends in `/rulesets/<ruleset id>` and
  whose condition names the `github_repository_ruleset` updates, and the fake session sent no
  request

### Requirement: The help of the converge command names the ruleset snapshot step

The help of `devops tf converge` SHALL name the ruleset snapshot step.

#### Scenario: The help text names the step

- **WHEN** a test invokes `devops tf converge --help`, and `uv run devops docs check` runs
- **THEN** the help names the ruleset snapshot step, and `docs/commands/tf.md` holds the same help text

### Requirement: Check in the plain apply path

The plain apply path of `converge` SHALL run the ruleset snapshot before the apply and the check
after it, as the reviewed path does.

#### Scenario: The plain path applies a plan that updates one ruleset

- **WHEN** a test calls `converge` with no reviewed plan and a plan that updates one
  `github_repository_ruleset`
- **THEN** the run writes the before snapshot and reads the ruleset again after the apply

### Requirement: Converge passes no color to each OpenTofu step

`_tofu` of `devops tf converge` SHALL pass `-no-color` to OpenTofu directly after the subcommand of the step, for each step that the run starts: `init`, `plan`, `show` and `apply`. OpenTofu v1.13.13 refuses `-no-color` before the subcommand with `Error: Failed to parse command-line options`. The request plan of `plan_converge` SHALL hold the same argument list, so the dry run prints the exact commands that the run starts.

#### Scenario: Each converge step runs OpenTofu with no color

- **WHEN** a test runs `devops tf converge` against a stubbed process edge and records the argument list of each `tofu` call
- **THEN** each recorded argument list holds `-no-color` directly after the subcommand of the step

#### Scenario: The dry run lists the same OpenTofu commands

- **WHEN** a test runs `devops tf converge tf/github/dan-petty --dry-run`
- **THEN** each printed OpenTofu command holds `-no-color` directly after the subcommand of the step

### Requirement: A failed converge step keeps each OpenTofu error diagnostic

A failed step of `devops tf converge` SHALL put in the detail of its `TFConvergeError` each line that is not blank, from the first `Error:` line to the end of the output of OpenTofu. The detail therefore holds each message, each resource address of a `with` line and each paragraph that explains the message. It SHALL NOT put in the detail the output of the step only as the last five lines when the output holds an `Error:` line.

#### Scenario: OpenTofu reports two errors

- **WHEN** the output of a failed step holds two `Error:` diagnostics with their `with` lines and their source lines
- **THEN** the raised `TFConvergeError` holds both messages and both resource addresses

#### Scenario: The cause of the error follows the source line

- **WHEN** the output of a failed step holds an `Error:` line and a paragraph after the source lines that explains it
- **THEN** the raised `TFConvergeError` holds the paragraph

### Requirement: A converged step error holds no ANSI escape sequence

The detail of a failed step of `devops tf converge` SHALL hold no ANSI escape sequence, also when the output of OpenTofu holds color sequences.

#### Scenario: The output wraps the error in color sequences

- **WHEN** the output of a failed step wraps each `Error:` label, its message and its `with` line in ANSI escape sequences
- **THEN** the raised `TFConvergeError` holds those messages and addresses, and no `\x1b` character

### Requirement: A converged step detail is redacted

The detail of a failed step of `devops tf converge` SHALL pass through the masking of `DevOpsCLIError`, so a secret value or a URL userinfo in the output of OpenTofu reaches no part of the raised `TFConvergeError`.

#### Scenario: The output of the error holds a credential and a URL userinfo

- **WHEN** the output of a failed step holds an `Error:` diagnostic whose message holds a synthetic GitHub token, and an `Error:` diagnostic whose message holds a URL with a user and a password
- **THEN** the raised `TFConvergeError` holds the masked forms of the token and of the userinfo, and no part of their values

### Requirement: A failed converge step with no Error line keeps the last five lines

When the output of a failed step of `devops tf converge` holds no `Error:` line, the detail of the raised `TFConvergeError` SHALL be the last five lines of the output, with no ANSI escape sequence.

#### Scenario: OpenTofu stops with no Error line

- **WHEN** the output of a failed step holds no `Error:` line and several lines of text
- **THEN** the raised `TFConvergeError` holds the last five of those lines and no earlier line
