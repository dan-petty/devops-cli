# Tasks

## 1. Schema, Record Key, and Refine State Machine

- [x] 1.1 Add `RefineRecordKey.WAIT_UNTIL`, bump `CONST_ROADMAP_REFINE_RULES_SINCE`, and add `wait_until` messages in `messages.py`. Changes: `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/lang/en/messages.py`.
- [x] 1.2 Add `wait_until: AwareDatetime | None = None` to `RefinementProposal`, `NextStep.DATE`, and date-wait handling in `check_ready`, `next_step_of`, `_resolve_release_block`, `_still_waiting`, and `_refine_marks`. Changes: `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/ai/tasks/roadmap_refine_reply.md`.

## 2. Due Evaluation, Docs, and Tests

- [x] 2.1 Add `now` and date-wait wakeup support to `DueSubject` / `due_jobs`. Changes: `src/devops_cli/roadmap/due.py`.
- [x] 2.2 Document `wait_until` in `docs/roadmap/refine.md` and `openspec/specs/roadmap-refine/waits/spec.md`, and add `wait_until` unit and integration tests. Changes: `docs/roadmap/refine.md`, `tests/roadmap/refine/test_roadmap_refine_wait_until.py`.
