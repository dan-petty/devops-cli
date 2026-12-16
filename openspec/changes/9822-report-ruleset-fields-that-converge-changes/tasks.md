# Tasks

## 1. Snapshot the updated rulesets and report an unplanned field (behavior)

Kind: behavior. Reads: `src/devops_cli/tf/converge.py`, `src/devops_cli/lang/en/errors.py`,
`src/devops_cli/lang/en/messages.py`, `tests/tf/test_converge.py`. Changes:
`src/devops_cli/tf/converge.py`, `src/devops_cli/lang/en/errors.py`,
`src/devops_cli/lang/en/messages.py`, `tests/tf/test_converge.py`.

- [x] 1.1 Add the failing tests `test_ruleset_snapshot_reports_a_field_that_the_plan_does_not_change`,
  `test_ruleset_snapshot_accepts_a_field_that_the_plan_changes`,
  `test_ruleset_snapshot_maps_the_required_check_alias`, `test_ruleset_snapshot_ignores_updated_at`,
  `test_ruleset_snapshot_writes_the_before_answer_to_the_backup_folder` and
  `test_ruleset_snapshot_sends_no_get_without_a_ruleset_update` to `tests/tf/test_converge.py`.
  The first test asserts the `TFConvergeError` names the repository,
  `rules.pull_request.parameters.require_extra_approval_for_unattributed_changes`, both values and
  the before backup file. The fixture `_ruleset_fields` holds the plan body; the `RulesetApi` fake
  holds the live ruleset. The apply call mutates the held live body between the two GETs through
  the `side_effect` of its `ProcessAnswer`.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py -k ruleset_snapshot`
- [x] 1.2 Add `planned_ruleset_updates`, `snapshot_rulesets`, `check_ruleset_snapshots`,
  `ruleset_differences`, `_plan_changes_path`, the `RulesetUpdate` and `RulesetSnapshot`
  dataclasses, `_RULESET_SNAPSHOT_SKIP`, `_PLAN_RULE_NAMES` and `_PLAN_PARAMETER_NAMES` to
  `src/devops_cli/tf/converge.py`. Add `converge_ruleset_changed` to `TfErrorMessages` in
  `src/devops_cli/lang/en/errors.py` and `converge_ruleset_field` to `TfMessages` in
  `src/devops_cli/lang/en/messages.py`. Call the snapshot before `apply_checked_plan` and the
  check after it in `_apply_reviewed_plan`, and pass `session` and the backup folder from `converge`
  to that function.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py -k ruleset_snapshot`
- [x] 1.3 Regenerate the command reference after the change of `src/devops_cli/lang/en/errors.py`
  and `src/devops_cli/lang/en/messages.py`. The new strings are not part of the help of a command,
  so the command writes the same pages, and the group runs it as the rules of the repository ask.
  Verification: `$ uv run devops docs generate && uv run devops docs check`

## 2. Run the check in the plain apply path (behavior)

Kind: behavior. Reads: `src/devops_cli/tf/converge.py`, `tests/tf/test_converge.py`. Changes:
`src/devops_cli/tf/converge.py`, `tests/tf/test_converge.py`.

- [x] 2.1 Add the failing test `test_ruleset_snapshot_runs_in_the_plain_path` to
  `tests/tf/test_converge.py`. The test calls `converge` with no reviewed plan, a plan that
  updates one `github_repository_ruleset`, and the backup folder under `tmp_path`. It asserts that
  the before file exists and that the fake session read the ruleset again after the apply.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py -k ruleset_snapshot_runs_in_the_plain_path`
- [x] 2.2 Call `snapshot_rulesets` before `apply_checked_plan` and `check_ruleset_snapshots`
  after it in the plain path of `converge`, inside the `with tempfile.TemporaryDirectory()` block.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py -k ruleset_snapshot`

## 3. List the new GET requests in the dry run (behavior)

Kind: behavior. Reads: `src/devops_cli/tf/converge.py`, `src/devops_cli/dry_run/requests.py`,
`tests/tf/test_converge.py`. Changes: `src/devops_cli/tf/converge.py`,
`tests/tf/test_converge.py`.

- [ ] 3.1 Add the failing test `test_ruleset_snapshot_is_listed_in_the_dry_run` to
  `tests/tf/test_converge.py`. The test calls `plan_converge` with a `ConvergeContext` for the
  private root with a plan file and for the plain root without a plan file. It asserts that each
  list holds a `GET` whose path ends in `/rulesets/<id>` and whose condition names the
  `github_repository_ruleset` updates, and that the fake session sent no request.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py -k ruleset_snapshot_is_listed_in_the_dry_run`
- [ ] 3.2 Add the listing GET, the by-ID GET and the after-apply by-ID GET to `plan_converge` in
  the reviewed branch and in the plain branch, with the conditions of design.md D7. Do not run
  `tofu show` and do not read the plan file.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py -k ruleset_snapshot`

## 4. Name the step in the help and the documents (behavior)

Kind: behavior. Reads: `src/devops_cli/tf/converge.py`, `src/devops_cli/commands/tf.py`,
`docs/commands/tf.md`, `tests/tf/test_converge.py`. Changes: `src/devops_cli/tf/converge.py`,
`src/devops_cli/commands/tf.py`, `docs/commands/tf.md`, `tests/tf/test_converge.py`.

- [ ] 4.1 Add the failing test `test_ruleset_snapshot_names_the_step_in_the_help` to
  `tests/tf/test_converge.py`. It invokes `devops tf converge --help` via `CliRunner` and checks
  `converge_mod.__doc__` so both name the ruleset snapshot step.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py -k ruleset_snapshot_names_the_step_in_the_help`
- [ ] 4.2 Add the snapshot step to the module docstring of `src/devops_cli/tf/converge.py` and to
  the docstring of `tf_converge` in `src/devops_cli/commands/tf.py`.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py -k ruleset_snapshot_names_the_step_in_the_help`
- [ ] 4.3 Run `uv run devops docs generate` and keep the regenerated `docs/commands/tf.md`, which
  holds the new sentence of the help.
  Verification: `$ uv run devops docs generate && uv run devops docs check`

## 5. Repository checks (verification)

- [ ] 5.1 Run the test file of the command.
  Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py`
- [ ] 5.2 Run the strict OpenSpec validation of the change.
  Verification: `$ uv run devops openspec validate 9822-report-ruleset-fields-that-converge-changes --strict`
- [ ] 5.3 Run the lint target of the repository.
  Verification: `$ make lint`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run pytest -n 4 tests/tf/test_converge.py -k ruleset_snapshot` on `origin/main` and post the `N passed` line in one comment on #9822.
- Pending an agent: after the merge, from a clean checkout of dan-petty/homelab at `origin/main`, run `uv run devops tf converge --dry-run tf/github/dan-petty` and post the GET lines that name the ruleset snapshot in the same comment on #9822.
- When a release of integrations/github models `require_extra_approval_for_unattributed_changes`, set its value in the `github_repository_ruleset` blocks of dan-petty/homelab and remove the check if the provider holds the field (integrations/terraform-provider-github#3768, #3664).
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
