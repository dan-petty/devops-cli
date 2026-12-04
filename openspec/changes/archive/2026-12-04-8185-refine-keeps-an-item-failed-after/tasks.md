# Tasks

## 1. Record the rules version on a job failure

Kind: behavior. Reads: `src/devops_cli/roadmap/refine/refine.py`, `tests/roadmap/refine/test_roadmap_refine_job_failure.py`. Changes: `src/devops_cli/roadmap/refine/refine.py`, `tests/roadmap/refine/test_roadmap_refine_failed_wait.py` (new).

New lines: `tests/roadmap/refine/test_roadmap_refine_failed_wait.py` 170

- [x] 1.1 Write `test_a_failed_round_records_the_rules_version` in `tests/roadmap/refine/test_roadmap_refine_failed_wait.py`: a round whose proposal holds an acceptance criterion with an empty `then` records `refine.rules` equal to `CONST_ROADMAP_REFINE_RULES_SINCE`. The test fails on the base, where `_failure_marks` in `src/devops_cli/roadmap/refine/refine.py` writes no `refine.rules`
  - Verification: `$ uv run devops ci test tests/roadmap/refine/test_roadmap_refine_failed_wait.py` fails on the base
- [x] 1.2 Write `RefineRecordKey.RULES` with `_RULES_VERSION` in the failure branch of `_failure_marks` in `src/devops_cli/roadmap/refine/refine.py`, and state the key in its docstring
  - Verification: `$ uv run devops ci test tests/roadmap/refine/test_roadmap_refine_failed_wait.py` passes

## 2. Give a failed item of the older rules one new round

Kind: behavior. Reads: `src/devops_cli/roadmap/refine/refine.py`, `tests/roadmap/refine/test_roadmap_refine_job_failure.py`, `tests/roadmap/refine/test_roadmap_refine_person_wait.py`. Changes: `src/devops_cli/roadmap/refine/refine.py`, `tests/roadmap/refine/test_roadmap_refine_failed_wait.py`.
Adds: `_rules_version`, `_failed_wait_restarted`

- [x] 2.1 Write the tests in `tests/roadmap/refine/test_roadmap_refine_failed_wait.py` for an unchanged item with `refine.next_step` `failed`, `refine.tries` `3` and no `refine.rules` that the round refines with its count of tries at `1`, for an unchanged item whose `refine.rules` holds the present version that the round leaves waiting with no model call, and for 3 new failures that set `failed` with the present version and give the item no fourth round. They fail on the base, where the step `failed` waits for a body edit alone
  - Verification: `$ uv run devops ci test tests/roadmap/refine/test_roadmap_refine_failed_wait.py` fails on the base
- [x] 2.2 Add `_rules_version` and `_failed_wait_restarted` to `src/devops_cli/roadmap/refine/refine.py`, give the `failed` step its rule in `_settled_step_wait`, where it waits for a body edit only while the present rules set it, and start the count of tries at 1 in `_tries_on` for a failed wait that the older rules set. State the rule in the docstring of the module and of `_settled_step_wait`. The rule stays in `_settled_step_wait` and not in a case of `_still_waiting`, because a case there puts that function over the complexity cap of 10
  - Verification: `$ uv run devops ci test tests/roadmap/refine/test_roadmap_refine_failed_wait.py` passes

## 3. Move the time of the rules

Kind: behavior. Reads: `src/devops_cli/config/constants.py`, `tests/roadmap/refine/test_roadmap_refine_person_wait.py`. Changes: `src/devops_cli/config/constants.py`, `tests/roadmap/refine/test_roadmap_refine_failed_wait.py`.

- [x] 3.1 Write `test_the_rules_time_is_later_than_the_last_rule_change` in `tests/roadmap/refine/test_roadmap_refine_failed_wait.py`: `CONST_ROADMAP_REFINE_RULES_SINCE` is later than 2026-12-03T16:00:00Z, the time of the last change to the rules, and later than 2026-11-29T18:43:00Z. The test fails on the base, where the constant holds 2026-12-03T16:00:00Z
  - Verification: `$ uv run devops ci test tests/roadmap/refine/test_roadmap_refine_failed_wait.py` fails on the base
- [x] 3.2 Set `CONST_ROADMAP_REFINE_RULES_SINCE` in `src/devops_cli/config/constants.py` to `datetime(2026, 12, 3, 18, 0, 0, tzinfo=UTC)`, and give its comment the rule of the failed step and the new round of the person wait that the older rules set
  - Verification: `$ uv run devops ci test tests/roadmap/refine/test_roadmap_refine_failed_wait.py` passes
- [x] 3.3 Run `tests/roadmap/test_roadmap_limit_classes.py` and confirm that the new time needs no entry in the table of the numeric limits, because it is no number
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_limit_classes.py` passes

## 4. State the rule in the guides

Kind: other. Reads: `docs/roadmap/refine.md`, `docs/ROADMAP_WORKFLOW.md`. Changes: `docs/roadmap/refine.md`, `docs/ROADMAP_WORKFLOW.md`.

- [x] 4.1 State in `docs/roadmap/refine.md` that a `failed` step that older rules set gets one new round with its count of tries at 1, name the new time of `CONST_ROADMAP_REFINE_RULES_SINCE`, and list `refine.rules` in the table of the record
  - Verification: `$ uv run devops ci docs` passes
- [x] 4.2 State in `docs/ROADMAP_WORKFLOW.md` that a round that records a job failure records `refine.rules` too
  - Verification: `$ uv run devops ci docs` passes

## Criteria

- Group 2: A test gives the selection of a round an item with `refine.next_step` `failed`, `refine.tries` 3, no `refine.rules` and an unchanged body. The round refines the item.
- Group 2: A test gives the selection an item whose `failed` record holds the present rules version and an unchanged body. The round does not refine the item, and the item waits for a body edit as before.
- Group 1: A test proves that a round with a failed form check records `refine.rules` with the present version.
- Group 2: A test proves that the new round of an item counts its tries from 1, and that 3 new failures set the step `failed` with the present version, so that the item gets no fourth round.
- Group 3: `CONST_ROADMAP_REFINE_RULES_SINCE` holds a time after 2026-11-29 18:43Z, and a test asserts it.
- Group 4: `docs/roadmap/refine.md` states that a `failed` step that older rules set gets one new round.
- Group 3: `uv run pytest tests/roadmap/refine` passes.

## Workflow follow-up

- Pending a person: before the merge, count the open items whose wait on a person the new time of the rules moves, with `uv run devops gh issue list --state open --limit 1500 --json number,body --jq '.[] | select((.body // "") | test("\"refine.next_step\": \"person\"")) | .number'` in each repository, and state the count in the pull request body.
- Pending a person: review the diff in tuicr (tuicr -r 44259ab5eb63b172830bb508b9fa733d428a084e..HEAD).
