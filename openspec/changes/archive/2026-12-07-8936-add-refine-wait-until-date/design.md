# Design: Refine wait ending on a date (`wait_until`, #8936)

## Context

Refine state lives in issue labels and the hidden JSON job record (`ADR 0042`). Using a typed `AwareDatetime` field on `RefinementProposal` avoids brittle free-text date regexes and reuses Pydantic validation already present in `checkout.py`.

## Decisions

- **`NextStep.DATE` precedes `NextStep.PERSON` after `open_questions`, `fits_one_pr`, and `blockers`:**
  - Open questions, splits, and open blockers take precedence; once clear, an active `wait_until` after `now` routes to `NextStep.DATE` without creating an `OwnerQuestion`.
- **`_still_waiting` short-circuits on clock for `NextStep.DATE`:**
  - When `now >= refine.wait_until`, `_still_waiting` immediately returns `None` without calling `comments_on` or invoking a model. Before `wait_until`, it avoids reading comments unless `comments_seen` differs from `item.comments`.
- **`due_jobs` check on `DueSubject.now`:**
  - `_new_or_judged_jobs` suppresses `Job.REFINE` only while `refine.next_step == "date"`, `refine.body_hash == outside_hash`, no `alternatives.verdict` is recorded, and `now < refine.wait_until`. At `now >= refine.wait_until`, `Job.REFINE` becomes due cleanly.
