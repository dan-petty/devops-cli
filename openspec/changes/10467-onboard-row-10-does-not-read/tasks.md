# Tasks

## 1. Row 10 reads the ruleset quality

Kind: behavior. Reads: `src/devops_cli/github/onboard/settings_rows.py`, `src/devops_cli/tf/converge.py`, `src/devops_cli/config/constants.py`, `tests/github/onboard/test_onboard_rows.py`, `tests/support/github_repository.py`. Changes: `tests/github/onboard/test_onboard_rows.py`, `src/devops_cli/tf/converge.py`, `src/devops_cli/github/onboard/settings_rows.py`.

- [ ] 1.1 Write the failing offline tests first in `tests/github/onboard/test_onboard_rows.py`, using the `onboard_github` harness, `serve_template(..., extra={"rulesets": [...]})`, `_run(..., only=frozenset({10}))`, `_row(report, 10)` and `onboard_github.writes()`. Set `onboard_github.state.code_quality = {"state": "configured"}` and seed a live `quality` ruleset with `enforcement: "active"`, `bypass_actors: []`, `conditions` equal to the `main` ruleset conditions and a `code_quality` (or `code_coverage`) rule. Cover: (a) active `quality` holding `code_quality` gives a `present` row 10, no changes and no write; (b) `quality` lacking `code_quality` gives `pending` with a change line naming `rules.code_quality` and a confirmed run sends `PUT /repos/example-org/app/rulesets/7`; (c) `quality` with a bypass actor, with `enforcement: "disabled"`, or with different `conditions` each gives `pending` with a change line naming `rules.code_quality`; (d) active `quality` holding `code_coverage` for a baseline `main` with `code_coverage` gives no change for `code_coverage`; (e) a non-moved baseline rule missing from live `main` still gives a change line naming that rule. On the base, the `code_quality` and `code_coverage` present cases fail because row 10 plans to add the moved rule to `main`.
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py` (fails before 1.2, passes after)
- [ ] 1.2 In `src/devops_cli/tf/converge.py`, rename `_quality_problems` to public `quality_problems` and update its one call in `move_rules`. In `src/devops_cli/github/onboard/settings_rows.py`, import `CONST_TF_CONVERGE_MAIN_RULESET`, `CONST_TF_CONVERGE_MOVED_RULES`, `CONST_TF_CONVERGE_QUALITY_RULESET` and `quality_problems`. Add a helper that finds the listed ruleset named `quality` in `ctx.rulesets`, reads it with `session.rest("GET", f"/repos/{ctx.repo}/rulesets/{id}")` through `_read_or_none`, and returns `None` on a missing listing entry or 404. In `ruleset_row`, before the loop over baseline rulesets, read `quality` once; when it is present, call `quality_problems(quality, main_baseline, [rule])` for each baseline `main` rule whose type is in `CONST_TF_CONVERGE_MOVED_RULES`, and keep the moved rule types for which the list is empty. After `desired` is computed for the baseline `main` ruleset and before `held_differences` or the write, filter those qualifying moved rule types out of `desired["rules"]` only when the ruleset name is `CONST_TF_CONVERGE_MAIN_RULESET`. Keep all other rulesets and non-moved rules unchanged, and keep the function within the complexity and nesting caps in `CONTRIBUTING.md` Quality limits.
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py tests/tf/test_converge.py`
  - Verification: `$ uv run ruff check src/devops_cli/github/onboard/settings_rows.py src/devops_cli/tf/converge.py tests/github/onboard/test_onboard_rows.py`
  - Verification: `$ uv run mypy src/devops_cli/github/onboard/settings_rows.py src/devops_cli/tf/converge.py`

## 2. Document row 10 handling of quality

Kind: documents. Reads: `docs/repos/onboard.md`, `src/devops_cli/github/onboard/settings_rows.py`. Changes: `docs/repos/onboard.md`.

- [ ] 2.1 Update the row 10 entry of the rows table in `docs/repos/onboard.md` to state that row 10 treats a rule in `CONST_TF_CONVERGE_MOVED_RULES` (`code_quality`, `code_coverage`) as present in `main` when the active ruleset `quality` holds it for the same branches with no bypass actor, and plans no change to `main` for it. Write the prose in ASD-STE100 and do not change the rows of other rows.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10467-onboard-row-10-does-not-read` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py tests/tf/test_converge.py` and post the pass count and the result of the row 10 `quality` tests in one comment on #10467.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
