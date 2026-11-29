# Proposal: Log tokens on intake result lines

## Issue

Closes #7150.

## Why

`plan_intake` executes the embedding batch and triage model calls without carrying per-candidate token totals onto `IntakeDecision`, so `apply_intake` logs `roadmap job result:` lines without `tokens=` and `devops roadmap eval grades` reports no efficiency metrics for `intake`.

## What Changes

- Add `tokens: int = 0` to `IntakeDecision` in `src/devops_cli/roadmap/intake/intake.py`.
- Capture embedding batch tokens in `_Planner._embed` using `attempt_context`, splitting them equally across the checked candidates served by the batch with any remainder on the first checked candidate.
- Capture per-candidate triage tokens in `_Planner.decide_all` using `attempt_context` and record `embed_tokens + triage_tokens` on each `IntakeDecision`.
- Pass `tokens=decision.tokens` from `apply_intake`, `_record_failed_candidate`, and `_reconcile_changed_candidate` to `_count_candidate` and `log_job_result`.
- Update `tests/support/roadmap_intake.py` and `tests/roadmap/intake/test_roadmap_intake_job_result.py`.

## Capabilities

### Modified Capabilities

- `roadmap-intake-writes`: Track triage and shared embedding batch tokens on `IntakeDecision` and emit `tokens=` on intake job result lines.

## Impact

- `src/devops_cli/roadmap/intake/intake.py`
- `tests/support/roadmap_intake.py`
- `tests/roadmap/intake/test_roadmap_intake_job_result.py`
- `openspec/specs/roadmap-intake-writes/spec.md`
