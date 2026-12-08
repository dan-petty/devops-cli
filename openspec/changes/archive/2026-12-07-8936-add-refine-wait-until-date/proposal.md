# Proposal: Add a refine wait that ends on a date (#8936)

## Why

Refine previously had no wait step that ended at a scheduled timestamp. Suspected blocks representing time windows (such as soak periods or future dates) fell back to `person` waits, posting unnecessary owner questions and failing to wake up automatically when the window elapsed.

## What Changes

1. **Structured `wait_until` field (`RefinementProposal`, `roadmap_refine_reply.md`):**
   - Add `wait_until: AwareDatetime | None = None` to `RefinementProposal`, rejecting naive timestamps without time zone info.
   - Update `src/devops_cli/ai/tasks/roadmap_refine_reply.md` so the model outputs a UTC `wait_until` when a suspected block names a known end time (and omits it when waiting on an unreleased dependency).
2. **`NextStep.DATE` & `RefineRecordKey.WAIT_UNTIL` (`refine.py`, `store.py`, `messages.py`, `constants.py`):**
   - Add `NextStep.DATE = "date"` and `RefineRecordKey.WAIT_UNTIL = "refine.wait_until"`.
   - Update `check_ready`, `next_step_of`, and `_resolve_release_block` so active `wait_until > now` keeps the item out of `Ready`, selects `NextStep.DATE` with no owner question, and preserves `suspected_block` even after live release resolution.
   - Update `_still_waiting` to return `None` at or after `refine.wait_until` and preserve the `date` wait before that time without reading comments unless the comment count moved.
   - Bump `CONST_ROADMAP_REFINE_RULES_SINCE` so existing waits re-evaluate once under the new rule.
3. **Due evaluation, Inbox & Explain (`due.py`, `explain.py`, `inbox.py`, `docs/roadmap/refine.md`):**
   - Add `now: datetime | None = None` to `DueSubject` so `due_jobs` keeps `Job.REFINE` dormant before `refine.wait_until` and makes it due at or after `refine.wait_until`.
   - `devops roadmap explain` reports the end time of a `date` wait while `devops roadmap inbox` does not list a `date` wait as a wait on a person.
