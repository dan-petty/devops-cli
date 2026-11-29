# Proposal: #6360

## Why
The result lines of `refine`, `alternatives`, and `refine_judge` emit no `tokens=` field, so `devops roadmap eval grades` reports null token efficiency for those workflows.

## What Changes
- Open `attempt_context()` around each per-item attempt in `refine` (`_refine_selected_candidates`), `refine_judge` (`judge`), and `alternatives` (`_settled`).
- Keep `refine_judge`'s `attempt_context()` nested inside `refine`'s attempt so `ContextVar` isolation records `refine` tokens separately from `refine_judge` tokens.
- Add unit tests verifying `tokens=` on each job's result lines, token isolation between `refine` and `refine_judge`, and non-null efficiency reporting in `grade_report`.

## Capabilities
- `roadmap-job-grades`: record `tokens=` on `refine`, `alternatives`, and `refine_judge` result lines via `attempt_context()`.

## Impact
- Modified: `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/refine/refine_judge.py`, `src/devops_cli/roadmap/alternatives.py`, `tests/roadmap/refine/test_roadmap_refine_job_result.py`, `tests/roadmap/test_roadmap_alternatives_job_result.py`, `tests/roadmap/test_job_grade_report.py`.

## Feasibility
Confirmed against `src/devops_cli/roadmap/job_result.py:300`, `src/devops_cli/roadmap/retitle.py:404`, `src/devops_cli/roadmap/refine/refine.py:4584`, `src/devops_cli/roadmap/refine/refine_judge.py:95`, and `src/devops_cli/roadmap/alternatives.py:1704`.

## Existing Tool Considered
None found (#6360 alternatives verdict `none`). Reuses the internal `attempt_context()` helper in `src/devops_cli/roadmap/job_result.py`.
