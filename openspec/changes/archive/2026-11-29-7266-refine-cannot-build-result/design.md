# Design

## Decisions
- **Person question precedence**: `_job_failure` passes `allow_empty_criteria=True` to `form_checks` and `form_check_details` when an open question ends with `(a person decides)` and `proposal.acceptance_criteria` is empty, while still failing incomplete criteria or other job failures.
- **Typed reply variant (`CannotBuild` & `RefineReply`)**: `CannotBuild` (`reason`, `evidence`) is separate from `RefinementProposal`, wrapped by `RefineReply` (`proposal` or `cannot_build`) so both object-root JSON-schema providers and existing flat-proposal tests continue to work via model normalization.
- **No retry until body edit**: Cannot-build writes `refine.next_step="person"` and `refine.cannot_build="true"` without writing a proposal section; `_still_waiting` settles `PERSON` waits with `refine.cannot_build="true"` until `refine.body_hash` changes.
- **Result line logging**: `cannot_build` logs `result=cannot_build` in `SUCCESS_RESULTS[RoadmapJob.REFINE]` with `class=none`; failed `acceptance_criteria` form checks add `stop_reason` and count `acceptance_criteria` on the result line.

## Rejected alternatives
- Free-text sentinel inside `RefinementProposal` (still triggers empty `acceptance_criteria` form checks).
- Top-level `RootModel[RefinementProposal | CannotBuild]` without an object wrapper (produces non-object JSON schema and alters validation error counts on injection tests).
