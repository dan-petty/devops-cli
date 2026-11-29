# Proposal: #7266

## Why
When an issue cannot be built as written, the refine model previously had no variant to report that outcome and returned a proposal with an empty `acceptance_criteria` list. Refine recorded that as a `form_check` job failure, retried up to three times, and left the item in New with no comment telling a person why. In addition, an empty `acceptance_criteria` list alongside an open `(a person decides)` question triggered the `acceptance_criteria` form check instead of asking the person first, and failed `acceptance_criteria` result lines lacked the stop reason and criterion count.

## What Changes
- Honor an open `(a person decides)` question before checking for an empty `acceptance_criteria` list.
- Add `CannotBuild` (`reason`, `evidence`) and `RefineReply` (`proposal` or `cannot_build`) to refine's structured reply schema and prompts, and accept `CannotBuild` from both the proposal step and investigation.
- When `cannot_build` is returned, write no proposal to the issue body, post one comment with `reason` and `evidence`, record `refine.next_step=person` and `refine.cannot_build=true`, skip retries until the issue body changes, and log `result=cannot_build` on the job result line without `class=form_check`.
- Record `stop_reason` and `acceptance_criteria` count on the result line whenever a `form_check` failure includes `acceptance_criteria`.
- Document the behavior in `docs/roadmap/refine.md` and the refine task prompts.

## Capabilities
- `roadmap-refine-cannot-build`: Report items that cannot be built as written with reason, evidence, person wait, and diagnostic form-check result lines.

## Impact
- Code: `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/job_result.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/repair.py`, `src/devops_cli/lang/en/messages.py`.
- Prompts & docs: `src/devops_cli/ai/tasks/roadmap_refine_reply.md`, `src/devops_cli/ai/tasks/roadmap_refine_proposal.md`, `src/devops_cli/ai/tasks/roadmap_refine_investigation.md`, `docs/roadmap/refine.md`.
- Tests: `tests/roadmap/refine/test_roadmap_refine_job_failure.py`, `tests/roadmap/refine/test_roadmap_refine_job_result.py`.

## Feasibility
Confirmed against `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/job_result.py`, and `docs/roadmap/refine.md`. Run records hold only failed check names and last error text, with no saved model replies, matching the requirement to log stop reason and criterion count on `acceptance_criteria` form checks.

## Existing Tool Considered
No open, maintained tool covers refine's structured reply policy, GitHub issue comment/mark persistence, or wait state machine; Pydantic (already used by the project) validates the typed reply variant. Estimated cost to build and keep in project code: ~15k tokens and 45 minutes.
