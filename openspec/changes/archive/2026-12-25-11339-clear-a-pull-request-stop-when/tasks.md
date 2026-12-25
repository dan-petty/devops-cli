# Tasks

## 1. Behavior: clear a plan pull request stop when the plan merges

- [x] 1.1 In `tests/roadmap/test_roadmap_stop_clear.py`, update the member list and source test (`test_the_clear_rules_hold_retry_and_continue_only_and_source_names_two_rules` at `:113-130`) to expect `["retry", "continue", "merged"]` and the source text `merged`. Add tests with the fake store and `PlannedChanges` for: a stop at `pull request` with `stage.pr` and no `implement.pr` whose change folder is in `planned` clears to Planned with one new comment naming the rule `merged` and the pull request; a stop at `pull request` with no change folder stays Blocked; a stop at `pull request` with `stage.pr` and a different `implement.pr` stays Blocked with a merged plan; a stop of a runner Job at `pull request` (`implement.stop_step` is `pull_request`) with `stage.pr` and no `implement.pr` stays Blocked with a merged plan; a stop at `group 1` stays Blocked with a merged plan; a claimed item and an item whose runner Job holds it stay Blocked with a merged plan; a Blocked label that a person set stays Blocked; a stop at another step and a stop of a separate delivery pull request, each with a merged plan, cause no fresh item read and no write. Clear `store.reads` after the setup of the no-read cases, because the setup reads the item. Rename the updated test to `test_the_clear_rules_hold_retry_continue_and_merged_and_source_names_them`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_stop_clear.py` (the member list and the cleared stop fail before task 1.2; the cases that stay Blocked pass before and after it)
- [x] 1.2 In `src/devops_cli/roadmap/stop_clear.py`, add the `merged` value to `ClearRule`, select it after `retry` and `continue`, and clear a stop when the stop step is the display name of `ImplementStep.PULL_REQUEST`, `stage.pr` is a decimal number, `implement.pr` is absent or equal to `stage.pr`, `implement.stop_step` is absent, and `plan_merged(item, planned)` is true. A decision carries the plan pull request number; keep the fresh read, `write_status` (Status Planned), the stop-key marks, and one comment. Change the marks branch so only `retry` merges `restart_marks`. Update the module docstring to name the three rules. Add the `stop_clear_merged` template to `src/devops_cli/lang/en/messages.py` and render it in the comment function. Do not add a GitHub request for the decision.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_stop_clear.py`
- [x] 1.3 Run the documentation generator after the message change and confirm that no generated document needs a diff.
  - Verification: `$ uv run devops docs generate`

## 2. Documents: name the merged rule and remove the Blocked statement

- [x] 2.1 Update `docs/ROADMAP_WORKFLOW.md`: add the row for the rule `merged` in the transitions table; in the sentence at `:143`, which gives the Status after the release of a claim, say that a Blocked Item keeps its Status until a clear rule of the list at `:245` runs; change `:245` from two rules to three rules and add the `merged` bullet with its conditions (step `pull request`, stop of the watch row on the plan pull request and not of a runner Job, change folder on the default branch, no GitHub request, `is_service_stop` keeps claimed, held and person-set items); add the `blocked --> planned` edge for the rule `merged` in the state diagram; and name the rule `merged` where `:330`, `:343` and `:402` say only `implement: retry` clears a stop. In `docs/CLUSTER.md`, item 16 (row `implement`), change "one of two rules" to three rules, and add the rule `merged` with the same conditions after the rule `continue`. In `CONTEXT.md:59` and in the row of the implement Job in `docs/ROUTINE_TASKS.md:58`, name the clear at the merge of the plan; the row also names "a new runner image", which clears no stop, so remove it there and in the module text of `src/devops_cli/roadmap/implement/implement_submit.py:50-56`. Write in ASD-STE100.
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Run the Markdown linter over the edited document and validate the change artifacts.
  - Verification: `$ uv run pre-commit run rumdl-check --all-files`
- [x] 2.3 Confirm the change validation passes with the stops delta that names three rules and the merged rule.
  - Verification: `$ openspec validate 11339-clear-a-pull-request-stop-when --strict`

## Workflow follow-up

- Archive the change after every task is ticked: `uv run devops openspec archive 11339-clear-a-pull-request-stop-when`.
- Pending an agent: run `uv run pytest -n 4 tests/roadmap/test_roadmap_stop_clear.py` and post in one comment on #11339 the result of the merged-rule tests; the tests shall pass.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
