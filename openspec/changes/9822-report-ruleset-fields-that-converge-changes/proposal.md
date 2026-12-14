# Proposal: #9822

## Why

`devops tf converge` applies a reviewed plan, and ADR 0046 says that the command allows nothing
that the merge did not approve. On 2026-12-13 an apply of the `tf/github/dan-petty` root turned on
`pull_request.require_extra_approval_for_unattributed_changes` on the ruleset `main` of a
repository. The plan, the drift check of the run and `devops tf drift` did not show the field
(#9822). The provider integrations/github v6.13.0 does not model the field
(integrations/terraform-provider-github#3768), so the provider state, the saved plan and the
refresh plan cannot hold it. The run must report each ruleset field that the apply changed and the
plan did not.

## What Changes

- `src/devops_cli/tf/converge.py` gets a snapshot step before the apply and a check after it, in
  both apply paths: `_apply_reviewed_plan` and the plain path of `converge`.
- Before the apply, the run finds each `github_repository_ruleset` with an `update` action in the
  saved plan, lists the rulesets of its repository, GETs the ruleset by name and target, and
  writes the answer to `backup_folder()`, beside the backups of the rule move.
- After the apply, the run GETs each saved ruleset again, writes that answer beside the first, and
  compares the two bodies. It reads one value per top-level field and one value per `parameters`
  entry of each rule, keyed by the rule `type`. It skips `updated_at`, which GitHub writes on each
  write.
- A changed field is expected only when the plan `before` and `after` differ at the mapped path. A
  fixed alias table maps the plan names that differ from the API names: `required_check` to
  `required_status_checks`, `required_code_scanning` to `code_scanning`, and
  `required_code_scanning_tool` to `code_scanning_tools`.
- The run stops with one `TFConvergeError` that names each repository, ruleset, field path, both
  values and the before backup file. The error says that the apply is done, because the check
  cannot prevent the change.
- `plan_converge` lists the new GET requests, so `devops tf converge --dry-run` shows them and
  sends none.
- `src/devops_cli/lang/en/errors.py` and `src/devops_cli/lang/en/messages.py` get the new strings.
- The module docstring of `src/devops_cli/tf/converge.py` and the help of `devops tf converge`
  name the step, and `docs/commands/tf.md` is regenerated.
- Tests in `tests/tf/test_converge.py` cover each acceptance case: an unplanned field, a
  plan-changed field, the alias, `updated_at` alone, a plan with no ruleset update, the backup
  file, the dry run, the plain path and the help text.
- The command output and its requests are observable, so the change carries a spec delta. No
  breaking change. The change fits one pull request.

## Capabilities

### New Capabilities

- `tf-converge-ruleset-check`: the ruleset snapshot and field check of `devops tf converge`, its
  error, its dry-run requests and its help text.

### Modified Capabilities

None. No existing capability owns the behavior of `devops tf converge`.

## Impact

- `src/devops_cli/tf/converge.py`, `src/devops_cli/commands/tf.py`,
  `src/devops_cli/lang/en/errors.py`, `src/devops_cli/lang/en/messages.py`,
  `tests/tf/test_converge.py`, `docs/commands/tf.md`.
- A run makes one listing GET and one by-ID GET for each updated ruleset before the apply, and one
  by-ID GET for each after it. It writes two JSON files for each ruleset in the backup folder.
- The check finds a change only after the apply made it. The backup holds the old value, and the
  run stops; a person or an agent must fix the field in the root.
- No new dependency, manifest or configuration.

## Feasibility

The premise holds in this checkout for the code that the change touches.

- `converge` applies the plan and then calls `require_no_drift`
  (`src/devops_cli/tf/converge.py:765-766` and `:830-831`). `require_no_drift` reads
  `read_plan_drift` (`src/devops_cli/tf/analysis.py:668`), which reads a refresh-only plan. That
  plan holds only the attributes that the provider models.
- `grep -rn "require_extra_approval_for_unattributed_changes" src tests` returns no line, so no
  code of this repository reads the field.
- The only ruleset GETs of the command are in `move_rules`
  (`src/devops_cli/tf/converge.py:371`, `:375`, `:382`, `:397`). No step reads a ruleset before or
  after the apply.
- The provider source is not in this checkout. The provider version v6.13.0, the two upstream
  issues and the cited provider lines (`github/rules.go:467-475`, `github/util_rules.go:440-447`,
  `github/util_rules.go:695-705`, `github/resource_github_repository_ruleset.go:818`) are from the
  evidence of #9822, not re-run here. The reproduction steps of #9822 (the three history calls and
  the schema read) are the probe, and they need the live ruleset and the provider schema.
- The API body shape is in `github/repository.yaml:21-60`. The plan block shape is in
  `tests/tf/test_converge.py:48-70`. The test plan at `tests/tf/test_converge.py:1388-1395`
  updates one ruleset.
- The change adds a guard over a set: each field of each ruleset that the saved plan updates. No
  tool counts the set before the apply, because the after answer does not exist yet. The run names
  each member that changed and the plan did not. The test plan holds one ruleset update, and the
  acceptance tests cover each field class: an unplanned field, a plan-changed field, the alias,
  `updated_at`, and no update. The live count of ruleset updates in `tf/github/dan-petty` is
  unverified: this checkout holds no saved plan of that root. The verification of task 1.1,
  `uv run pytest -n 4 tests/tf/test_converge.py -k ruleset_snapshot`, is the census of the test
  plan. Each member is restricted: the run stops on it and the error names it. No member is
  removed or allowlisted.

## Existing Tool Considered

The alternatives check of #9822 records the verdict `none`. `muhzuhaib/rulesnap`
(https://github.com/muhzuhaib/rulesnap) is archived. `UnitVectorY-Labs/ghrepocfg`
(https://github.com/UnitVectorY-Labs/ghrepocfg) plans declared YAML against live settings. Neither
reads the saved plan, neither compares two ruleset GETs around an apply, and neither reports a
field outside the provider schema. The provider gaps stay open
(integrations/terraform-provider-github#3768, #3664).

The change builds the check in `src/devops_cli/tf/converge.py`: about 120,000 tokens to build,
about 15,000 tokens each month to keep and fix, and 2 days elapsed. It deletes no internal code.
