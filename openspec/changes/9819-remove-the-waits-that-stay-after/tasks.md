# Tasks

## 1. The cap counts only the questions of a P0 or P1 item

- [ ] 1.1 Test that the cap counts only the comments that ask a person a question on a P0 or a P1 item, and that a P2 item keeps the count of every comment: two status lines on a P0 item leave the item to the round, two owner questions on a P1 item hold it, and two status lines on a P2 item hold it.
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/test_roadmap_refine_comment_cap.py`
- [ ] 1.2 Test that `owner_question.asks_a_person` holds for an owner-question frame and for a link comment, and not for the event line of a status or wait comment.
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/test_roadmap_refine_owner_question.py`
- [ ] 1.3 Add `asks_a_person` to `src/devops_cli/roadmap/owner_question.py`, count only it for an item whose Priority is in `CONST_ROADMAP_URGENT_PRIORITIES` in `_comment_cap` (`src/devops_cli/roadmap/refine/refine.py:4410`), and add the detail text of the plan and the warning of the cap for such an item to `src/devops_cli/lang/en/messages.py`.
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/test_roadmap_refine_comment_cap.py tests/roadmap/refine/test_roadmap_refine_owner_question.py tests/roadmap/refine/test_roadmap_refine_selection.py`

## 2. A P0 or P1 item waits 5 minutes for a provider, infrastructure or spend-limit failure

- [ ] 2.1 Test that `retry_after` gives 5 minutes to `provider`, `ci_infra` and `spend_limit` for a Priority of `CONST_ROADMAP_URGENT_PRIORITIES`, and the value of `RETRY_AFTER` to `parser`, `plan_defect`, a record with no class and a P2 item.
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/test_roadmap_failure.py -k "retry_after"`
- [ ] 2.2 Test that a P0 item that fails with a provider error is taken again 5 minutes later and not 4 minutes later, and that a P2 item waits 1 hour. Test that `devops roadmap explain` (`refine_left_out`) names 12:05 for a P1 item that failed at 12:00, and 13:00 for a P2 item: change `test_explain_gives_the_time_after_which_refine_takes_the_item_again` (`tests/roadmap/refine/test_roadmap_refine_failure_class.py:324-341`) to a P2 item, and add the P1 case.
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/refine/test_roadmap_refine_failure_class.py`
- [ ] 2.3 Add `URGENT_RETRY_CLASSES` and `URGENT_RETRY_AFTER` to `src/devops_cli/roadmap/failure.py`, take the Priority of the item in `retry_after`, and pass the Priority of the item from `_failed_lately` (`src/devops_cli/roadmap/refine/refine.py:4459`). Move each test that waits on a P1 item to a P2 item, because `seed_new_items` makes its first item a P1 (`tests/support/roadmap_refine.py:427`).
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/test_roadmap_failure.py tests/roadmap/refine/test_roadmap_refine_failure_class.py tests/roadmap/refine/test_roadmap_refine_failure_record.py tests/roadmap/refine/test_roadmap_refine_selection.py tests/roadmap/test_roadmap_other_rows_item_left.py`

## 3. Documents

- [ ] 3.1 State the questions of a P0 or P1 item in `docs/CLUSTER.md` and in `docs/roadmap/refine.md`, and the short wait of a P0 or P1 item for `provider`, `ci_infra` and `spend_limit` in `docs/roadmap/refine.md` and in the Refine row of the job-record table of `docs/ROADMAP_WORKFLOW.md` (line 162, which names the 1-hour wait of refine).
  - Verification: `$ uv run devops docs generate && uv run devops docs check`
- [ ] 3.2 Write the spec deltas (`roadmap-refine`, `roadmap-failure-taxonomy` and `roadmap-explain`).
  - Verification: `$ uv run devops openspec validate --all --strict`

## Workflow follow-up

- The third acceptance criterion of #9819 (the refusal rate) and part 3 are in #9899, which has no data to read today (see `proposal.md`, Feasibility). The check of the rate is the count of `refine_judge` lines with `result=refused` divided by all `refine_judge` lines, from Loki over the same 14 days, against the baseline of 37.5%.
- The target of this change: 7 days after the release that carries it, run `uv run devops roadmap eval funnel --since 2026-12-15 --repo dan-petty/devops-cli` and post the row `New (placed) to Ready` (items, median and p90) in one comment on #9819; the change holds its target when the median is below 3600 s and the p90 below 21600 s. The window starts on the day after this plan, and the report splits no Priority, so the row covers every item of the window.
- Pending a person: merge the pull request, because only a person merges a pull request outside homelab.
