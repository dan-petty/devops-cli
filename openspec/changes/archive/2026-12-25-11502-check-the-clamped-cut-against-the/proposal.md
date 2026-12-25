# Proposal: #11502

## Why

`fit_point_cuts` (`src/devops_cli/roadmap/outcome_fit.py`) checks the swapped halves with the raw cuts of `fit_cuts`, and `_clamp_value` then moves each cut to within 25 % of the previous cut. Nothing checks the moved cut. On the 40-case input of #11502 the raw `continue_below` is 0.225, the clamp moves it up to 0.375, and the result says `halves_passed` true while the written cut skips the 4 cases that must run. The weekly fit (`_fit_held_job_data`) can put such a file into a pull request, and `check_modes` accepts mode `on` for it, because the file reports that the halves passed (#11502).

## What Changes

- `fit_point_cuts` checks the clamped cuts with `evaluate_cuts` on all labelled fit cases, with the same `bar_fn` (default `_default_bar`) that gated the halves. When the bar fails on the clamped cuts, the function keeps the previous cuts, reports `halves_passed` false and `changed` false, and writes one log line with `halves_passed=false` and the lost count. The raw swapped-halves check stays before it.
- The fitted signal log lines move after the clamped check, so a fit that keeps the previous cuts writes only the lines of the previous values, and the log keeps one line per signal.
- `check_modes` (`src/devops_cli/roadmap/decision_table.py:109`) and `_fit_held_job_data` (`src/devops_cli/roadmap/outcome_fit.py:670`) stay unchanged: they trust `halves_passed` and `changed` of the fit result, which now state the bar of the cut that is written.
- The requirement `Per-run clamp` of `openspec/specs/decision-workflows/spec.md` states that the fit checks the clamped value against the bar and keeps the previous cuts when the bar fails.
- `docs/roadmap/decision-points.md` no longer says that `#10673` fits the cuts of `brain.reference_relevance`: `#10673` closed as not planned, and the point stays `off`.

The fit result of a comment or command changes, so the change carries a spec delta on `decision-workflows`.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `decision-workflows`: the `Per-run clamp` requirement states that the bar check of the fit applies to the cuts after the 25 % clamp, and that a failed check keeps the previous cuts with `halves_passed` false.

## Impact

- Source: `src/devops_cli/roadmap/outcome_fit.py` (`fit_point_cuts`).
- Tests: `tests/roadmap/test_roadmap_outcome_fit.py`.
- Documentation: `docs/roadmap/decision-points.md`.
- No new dependency, no new command, option or message, and no change to `decision_fit.py`, `decision_table.py` or the weekly fit caller.

## Feasibility

**Premise verdict:** holds

Confirmed in the plan run on the plan branch with `uv 0.13.15`, on the code of `2f7688f51`:

- `uv run python -c` reproduction of the steps of #11502: previous cuts `continue_below` 0.5 and `flag_at` 0.9 from `src/devops_cli/roadmap/references/reference_relevance_cuts.json`, 20 must-run cases (4 at 0.35, 16 at 0.9) and 20 must-not-run cases at 0.1. `fit_point_cuts` returned `halves_passed` `True`, `changed` `True`, `continue_below` `0.375`, and `evaluate_cuts` on the 40 cases returned `CutScore(cases=40, skipped=24, lost=4, lost_weight=4)`.
- The same probe shows `fit_cuts` on the 40 cases returns `Cut(continue_below=0.225, flag_at=0.35)` with `CutScore(cases=40, skipped=20, lost=0, lost_weight=0)`, so the loss comes from the clamp of `off_need` (previous 0.5, low 0.375) and not from the raw fit. `_clamp_value` holds the 25 % ratio (`outcome_fit.py:301-327`) and `fit_point_cuts` writes the clamped cut with no check after line 432 (`outcome_fit.py:448-510`).
- A second probe on the same function shows the opposite case: previous `continue_below` 0.8 and `flag_at` 0.95, 20 must-run cases (10 at 0.72, 10 at 0.95) and 20 must-not-run at 0.1. `fit_cuts` returns `continue_below` 0.41, the clamp writes 0.6, `halves_passed` is `True`, and `evaluate_cuts` on the clamped cut returns `lost=0`. So a clamped cut can pass the bar, and the new check keeps it.
- `_fit_held_job_data` calls `fit_point_cuts` and writes the file only when `res.changed` (`outcome_fit.py:696-709`); `check_modes` refuses mode `on` for a point of `FIT_BAR_POINTS` when `report["halves_passed"]` is not true (`decision_table.py:61-65`, `104`, `125-138`).
- The read-only snapshot of the repository shows `#10673` `closed` with `state_reason` `not_planned` (`issues/10673.json`). `docs/roadmap/decision-points.md:35` still reads "`#10673` fits the cuts from the logged links." and the same entry states **Mode now.** `off`.

## Existing Tool Considered

No open tool covers the need. The alternatives check in the body of #11502 (2026-12-25) records verdict `none`, `Tool: none found`: the need is an internal check of an internal fit function, and the issue names `evaluate_cuts` and the present bar function `_default_bar` as the check. The change adds no dependency and no new library, and deletes no internal code.

Cost to build: about 15 lines of source, about 3k tokens and about 1 hour elapsed. Cost to keep and fix: about 1k tokens.
