# Proposal: #4806

## Why
Refine reads no input from the question resolver (`devops roadmap resolve`, #4805, #4808) except person replies and the alternatives check. As a result, answers recorded by `resolve` never reach refine's proposal, and refine asks the same questions again (#4517, #4563, #4624).

## What Changes
- Add a `resolved` key beside `alternatives` in `_proposal_request`, carrying the item's `resolve.*` job record fields, parsed `resolve.answers` and `resolve.owner_asked` entries, and newest resolve-marked comment (`CONST_ROADMAP_RESOLVE_COMMENT_MARKER`).
- Document `resolved` beside `alternatives` in `src/devops_cli/ai/tasks/roadmap_refine_proposal.md`.
- Add `RefineRecordKey.RESOLVE_ANSWERS_HASH` (`refine.resolve_answers_hash`) in `src/devops_cli/roadmap/stores/store.py`, record it at each refine round, and re-select an item in refine selection when `resolve.answers_hash` differs from the last recorded hash even while `body_hash.is_unchanged` stays true.
- Exclude answered question hashes from `resolve.answers` (and resolved `OWNER` frames) so refine does not ask them again or leave person questions open for them.
- Convert `P_STEP` resolve answers into the `"Pending a person after the merge"` acceptance criterion without holding the item from Ready.
- Link `OWNER` frames created by `resolve` in `owner_answer_of` so trusted owner replies populate `owner_answer` and close the corresponding key question.
- Require an exact quote matching a tracked document (at the pinned commit `sha`) or a trusted author comment before writing `(owner decision)` or the `### Owner decisions` heading; mark unquoted analogy answers `(proposed, by the rule of #N)`.

## Capabilities
- `roadmap-refine/proposal`
- `roadmap-refine/selection`

## Impact
- `src/devops_cli/roadmap/stores/store.py`
- `src/devops_cli/roadmap/refine/refine_resolve.py`
- `src/devops_cli/roadmap/refine/refine.py`
- `src/devops_cli/ai/tasks/roadmap_refine_proposal.md`
- `tests/roadmap/refine/test_roadmap_refine_resolve.py`

## Feasibility
Confirmed against `origin/main`: `ResolveRecordKey` (`resolve.answers`, `resolve.answers_hash`, `resolve.owner_asked`, `resolve.commented_at`) and `resolve_answer.py` from #4805 and #4808 are merged, and `due_jobs` wiring was deferred to #8528.

## Existing Tool Considered
An internal change inside `src/devops_cli/roadmap/refine/` in the pattern of `_alternatives_request` (#2652), as confirmed by the 2026-12-02 alternatives check (`none`). Estimated cost: ~60,000 tokens and 2 hours.
