# Design

## Decisions
- **Separate `resolved` request key**: Add `"resolved"` beside `"alternatives"` in `_proposal_request` via `_resolved_request`, keeping the alternatives gate isolated from resolve inputs.
- **Refine-only `refine.resolve_answers_hash` record key**: Store the last consumed `resolve.answers_hash` under `RefineRecordKey.RESOLVE_ANSWERS_HASH` rather than folding resolve state into `body_hash.is_unchanged`, so `trust.is_approved` preserves its body-only approval contract.
- **Dedicated `refine_resolve.py` helper module**: Keep resolve record parsing, `OWNER` frame resolution, `P_STEP` criterion synthesis, and verified-quote owner-decision checks in `src/devops_cli/roadmap/refine/refine_resolve.py`, invoked cleanly by `refine.py`.
- **Verified-quote gate on `(owner decision)` and `### Owner decisions`**: Only emit `(owner decision)` and `### Owner decisions` for answers backed by an exact quote matching a tracked file at `sha`, a trusted author comment, or an outside `## Owner decisions` section; unverified analogy answers get `(proposed, by the rule of #N)` instead of falling through as owner decisions.
- **Defer `due_jobs` trigger to #8528**: Keep body/comment selection and `resolve.answers_hash` re-selection in `refine.py` and defer `due.py` / `refine.at` wiring to #8528.

## Rejected alternatives
- Mixing resolve answers into `request["alternatives"]`: breaks the alternatives gate schema.
- Adding `resolve.answers_hash` into `body_hash.is_unchanged`: would invalidate bot-item judge approvals (`trust.is_approved`) whenever `resolve` runs.
- Adding `refine.at` and `due_jobs` predicates before `#5504` / `#8528`: explicitly deferred by the refined plan.
