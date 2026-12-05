# Proposal: #4867

## Why
When the refine judge refuses a proposal at `CONST_ROADMAP_REFINE_MAX_TRIES` (3), `_tries_on` in `src/devops_cli/roadmap/refine/refine.py` returns `failed` without checking whether open findings fell. An item that reduced its findings must wait for a manual body edit.

## What Changes
- Add `CONST_ROADMAP_REFINE_MAX_TRIES_CEILING: Final[int] = 5` next to `CONST_ROADMAP_REFINE_MAX_TRIES` in `src/devops_cli/config/constants.py`, and register it in `tests/roadmap/test_roadmap_limit_classes.py`.
- Update `_tries_on` (and `_failure_line` / `_recorded_failure` limit formatting) in `src/devops_cli/roadmap/refine/refine.py` so a judge refusal that brings `refine.tries` to 3 or 4 returns `retry` when the prior failed round on the same body was `judge_refused` and this refusal holds fewer open findings. Equal or higher counts, non-`judge_refused` checks, and `tries >= 5` return `failed`.
- Update `failure.error` (`refine.failure`) on an extended try to name the extension and both finding counts (`prior` and `current`).
- Document the soft cap and hard ceiling in the job-failure section of `docs/roadmap/refine.md`.

## Capabilities

### Modified Capabilities
- `roadmap-refine/review`: Add soft-cap tries extension while judge findings fall, up to hard ceiling 5, and extension count reporting in `refine.failure`.

## Impact
- `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/lang/en/messages.py`, `docs/roadmap/refine.md`, `tests/roadmap/test_roadmap_limit_classes.py`, `tests/roadmap/refine/test_roadmap_refine_trust.py`.

## Feasibility
Confirmed against `origin/main` in `w-4867`: `CONST_ROADMAP_REFINE_MAX_TRIES` is `3`, `_tries_on` and `_refusal` exist in `refine.py`, `RefineRecordKey.JUDGE_FINDINGS` stores one finding per line, and `docs/roadmap/refine.md` holds the job-failure section.

## Existing Tool Considered
Reuses the falling-error soft-cap rule of `src/devops_cli/roadmap/steps/fix_checks.py` and the existing `pydantic-ai` review judge. No new model call, setting, or decision point is added (~30 lines in `refine.py` plus tests; estimated cost under 0.2M tokens).
