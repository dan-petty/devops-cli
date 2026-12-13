# Tasks

## 1. A suspected block of another service repository records a blocker

- [x] 1.1 Write the failing tests in the new file `tests/roadmap/refine/test_roadmap_refine_cross_repo_block.py`, as decisions 1, 2 and 5 of design.md write them. Each test calls `seed_visibility(is_private=True)` on both stores, sets `DEVOPS_CLI_SERVICE_REPOS` with `monkeypatch.setenv` to `["dan-petty/devops-cli", "dan-petty/homelab"]`, makes `InMemoryRoadmapStore(repo="dan-petty/homelab")`, and installs an opener with `install_roadmap_store` that returns that store and raises for any other repository, as `tests/roadmap/refine/test_roadmap_refine_person_wait.py` does in `test_cross_repo_service_issue_close_wakes_person_wait_and_unconfigured_repo_sends_no_request`. `test_open_service_repository_issue_in_a_suspected_block_records_a_blocker_and_asks_no_question` answers a proposal whose suspected block is `The close of dan-petty/homelab#<n> adds the metric to CONTEXT.md` and asserts that `refine.next_step` is `blocked`, `refine.blocked_by` is `dan-petty/homelab#<n>` and `owner_question.hash` is unset. The round that refines the item does not write `refine.wait_refs`; the next selection pass writes it. So the test runs a second `refine_round` and then asserts that `refine.wait_refs` is `dan-petty/homelab#<n>,CONTEXT.md`. `test_a_change_of_a_cited_path_does_not_wake_a_cross_repository_block` runs the same round, calls `store.seed_commit("CONTEXT.md", at=refine_comment_at(store, number) + timedelta(minutes=5))`, and asserts that `plan_refine` refines no item, waits on the item with the step `blocked`, and makes no model call (`proposal_calls`). `test_the_close_of_the_recorded_blocker_wakes_the_item` closes that issue with `close_by_hand(n, CloseReason.COMPLETED)` on the other store and asserts that the next round refines the item, where the fake repeats the proposal of the first round. `test_a_closed_issue_of_a_service_repository_keeps_the_person_step` and `test_a_repository_outside_service_repos_keeps_the_person_step_and_sends_no_request` assert the step `person`, an unset `refine.blocked_by`, and no store call for `acme/other`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_cross_repo_block.py`

- [x] 1.2 Add `_suspected_repository_blockers` beside `_resolve_release_block`, add the references that it gives to the effective blockers of `refine_one_item` after the call of `_resolve_release_block`, each reference once, and name the suspected block of the proposal as a source of such a blocker in the docstring of `refine_one_item`, as decision 1 of design.md writes it.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_cross_repo_block.py`

- [x] 1.3 Check that the waits that the change does not touch still hold: the refine tests pass.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine`

## 2. The rules version of the new step

- [x] 2.1 Add the failing guard test `test_refine_rules_since_is_later_than_2026_12_09` to `tests/roadmap/refine/test_roadmap_refine_person_wait.py`, beside `test_refine_rules_since_is_later_than_2026_11_21`: it asserts that `constants.CONST_ROADMAP_REFINE_RULES_SINCE > datetime(2026, 12, 9, 13, 0, tzinfo=UTC)`, the time that the constant holds before this change.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_person_wait.py -k rules_since`

- [x] 2.2 Set `CONST_ROADMAP_REFINE_RULES_SINCE` to a time later than `2026-12-09T13:00:00+00:00` and no later than the merge of the pull request (`2026-12-12T13:50:00+00:00` is the time of this plan), and name #9123 in the comment above it, as decision 4 of design.md writes it.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_person_wait.py -k "rules_since or older_rules or current_rules"`

## 3. The refine page states the new rule

- [x] 3.1 Change the rule of a suspected block in `docs/roadmap/refine.md` so that a suspected block that names an open issue of a `service.repos` repository holds the item `blocked` with that issue in `refine.blocked_by` and asks no person, that only the close of that issue ends the wait, and that a suspected block which names no issue that holds the item back stays a `person` wait unless `wait_until` gives a known UTC end time; then set the time of the constant in that file to the value of task 2.2, as decision 4 of design.md writes it.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_person_wait.py -k prompts_and_docs`
  Verification: `$ uv run devops docs check`

## 4. The whole change passes the checks of the repository

- [x] 4.1 Run the lint target of the repository and the tests of the package that the change touches.
  Verification: `$ make lint`
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run devops roadmap explain <n>` for #6003, #5011 and #8889 and read the job record of each one (`refine.next_step` is `blocked` and `refine.blocked_by` is the `owner/name#<n>` reference). Post the result in one comment on #9123. Each item waits on that issue, with no owner question in its comments after the round. `devops roadmap inbox` cannot show this result, because it lists no refine item that waits at the step `blocked`.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
