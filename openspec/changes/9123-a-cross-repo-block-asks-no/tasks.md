# Tasks

## 1. The census of the repositories that can block an item

- [ ] 1.1 Run the census of the `service.repos` set and decide each repository that the output names. A repository of the set is allowlisted: an open issue of it that a suspected block names becomes a blocker of the item. A repository that the output does not name is removed: a reference to it holds nothing back and the round sends no request for it. A checkout whose `service.repos` is `not set`, as the run of this plan prints it, names no member of the set.
  Verification: `$ uv run devops config show`

## 2. A suspected block of another service repository records a blocker

- [ ] 2.1 Write the failing tests in the new file `tests/roadmap/refine/test_roadmap_refine_cross_repo_block.py`, as decisions 1, 2 and 5 of design.md write them. Each test calls `seed_visibility(is_private=True)` on both stores, sets `DEVOPS_CLI_SERVICE_REPOS` with `monkeypatch.setenv` to `["dan-petty/devops-cli", "dan-petty/homelab"]`, makes `InMemoryRoadmapStore(repo="dan-petty/homelab")`, and installs an opener with `install_roadmap_store` that returns that store and raises for any other repository, as `tests/roadmap/refine/test_roadmap_refine_person_wait.py:761-806` does. `test_open_service_repository_issue_in_a_suspected_block_records_a_blocker_and_asks_no_question` answers a proposal whose suspected block is `The close of dan-petty/homelab#<n> adds the metric to CONTEXT.md` and asserts that `refine.next_step` is `blocked`, `refine.blocked_by` is `dan-petty/homelab#<n>`, `owner_question.hash` is unset, and `refine.wait_refs` is `dan-petty/homelab#<n>,CONTEXT.md`. `test_a_change_of_a_cited_path_does_not_wake_a_cross_repository_block` runs the same round, calls `store.seed_commit("CONTEXT.md", at=refine_comment_at(store, number) + timedelta(minutes=5))`, and asserts that `plan_refine` refines no item, waits on the item with the step `blocked`, and makes no model call (`proposal_calls`). `test_the_close_of_the_recorded_blocker_wakes_the_item` closes that issue with `close_by_hand(n, CloseReason.COMPLETED)` on the other store and asserts that the next round refines the item, where the fake repeats the proposal of the first round. `test_a_closed_issue_of_a_service_repository_keeps_the_person_step` and `test_a_repository_outside_service_repos_keeps_the_person_step_and_sends_no_request` assert the step `person`, an unset `refine.blocked_by`, and no store call for `acme/other`.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_cross_repo_block.py`

- [ ] 2.2 Add `_suspected_repository_blockers` beside `_resolve_release_block` (`src/devops_cli/roadmap/refine/refine.py:5544`), add the references that it gives to the effective blockers of `refine_one_item` after the call of `_resolve_release_block` (`refine.py:5885-5895`), each reference once, and name the suspected block of the proposal as a source of such a blocker in the docstring of `refine_one_item` (`refine.py:5706-5708`), as decision 1 of design.md writes it.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_cross_repo_block.py`

- [ ] 2.3 Check that the waits that the change does not touch still hold: the refine tests pass.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine`

## 3. The rules version of the new step

- [ ] 3.1 Add the failing guard test `test_refine_rules_since_is_later_than_2026_12_09` to `tests/roadmap/refine/test_roadmap_refine_person_wait.py`, beside `test_refine_rules_since_is_later_than_2026_11_21` (line 680): it asserts that `constants.CONST_ROADMAP_REFINE_RULES_SINCE > datetime(2026, 12, 9, 13, 0, tzinfo=UTC)`, the time that the constant holds before this change.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_person_wait.py -k rules_since`

- [ ] 3.2 Set `CONST_ROADMAP_REFINE_RULES_SINCE` (`src/devops_cli/config/constants.py:3859`) to a time later than `2026-12-09T13:00:00+00:00` and no later than the merge of the pull request (`2026-12-12T13:50:00+00:00` is the time of this plan), and name #9123 in the comment above it, as decision 4 of design.md writes it.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_person_wait.py -k "rules_since or older_rules or current_rules"`

## 4. The refine page states the new rule

- [ ] 4.1 Change `docs/roadmap/refine.md:50` so that a suspected block that names an open issue of a `service.repos` repository holds the item `blocked` with that issue in `refine.blocked_by` and asks no person, that only the close of that issue ends the wait, and that a suspected block which names no issue that holds the item back stays a `person` wait unless `wait_until` gives a known UTC end time; then set the time of the constant at `docs/roadmap/refine.md:36` to the value of task 3.2, as decision 4 of design.md writes it.
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_person_wait.py -k prompts_and_docs`
  Verification: `$ uv run devops docs check`

## 5. The whole change passes the checks of the repository

- [ ] 5.1 Run the lint target of the repository and the tests of the package that the change touches.
  Verification: `$ make lint`
  Verification: `$ uv run pytest -n 4 tests/roadmap/refine`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run devops roadmap inbox` and post in one comment on #9123 each blocked line whose cause is an `owner/name#<n>` reference of another repository; the result shows an item whose suspected block names an open issue of a `service.repos` repository waiting on that issue, with no owner question in its comments after the round.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
