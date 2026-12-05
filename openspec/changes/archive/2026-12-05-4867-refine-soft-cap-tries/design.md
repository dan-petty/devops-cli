# Design: #4867 Refine Judge Refusal Soft Cap

## Goals / Non-Goals
- **Goals**: Make `CONST_ROADMAP_REFINE_MAX_TRIES` (3) a soft cap for `judge_refused` failures when open findings strictly decrease relative to the prior `judge_refused` round on the same body, capped by `CONST_ROADMAP_REFINE_MAX_TRIES_CEILING` (5).
- **Non-Goals**: Do not change the hard limit of 3 tries for form checks or unanswered questions; do not add a setting, decision point, or model call.

## Decisions
- **Deterministic rule in `_tries_on`**: Check `same_body` and `not restarted`, verify prior `RefineRecordKey.FAILED_CHECK == JobCheck.JUDGE_REFUSED.value`, count non-empty lines of `RefineRecordKey.JUDGE_FINDINGS`, and compare against `len(failure.findings)`. When `tries < CONST_ROADMAP_REFINE_MAX_TRIES_CEILING` and the new count is strictly smaller, return `NextStep.RETRY` and annotate `failure.error` with the extension message naming both finding counts.
- **Ceiling Constant**: Add `CONST_ROADMAP_REFINE_MAX_TRIES_CEILING: Final[int] = 5` next to `CONST_ROADMAP_REFINE_MAX_TRIES` and register it under `kept` in `tests/roadmap/test_roadmap_limit_classes.py`.
