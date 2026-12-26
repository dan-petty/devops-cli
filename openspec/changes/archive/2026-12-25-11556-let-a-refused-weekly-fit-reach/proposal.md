# Proposal

## Why

Since `#11502` closed as completed, `fit_point_cuts` in `src/devops_cli/roadmap/outcome_fit.py` refuses a clamped cut that misses the fit bar and keeps the previous cuts. The 25% clamp then turns a correct cut more than 25% away into a weekly loop: each run clamps toward the correct cut, the clamped cut fails the bar, the fit keeps the old cut, and the next week starts at the old cut again. The point never reaches its correct cut, and no report names the refusal (#11556).

## What Changes

- `fit_point_cuts` writes the refused clamped cuts with `halves_passed` false when they lose no more cases that must run, and no more of their weight, than the cuts that they replace. Else it keeps the previous cuts. When the clamped cuts miss the bar, it also keeps the previous cuts if these and the records hold other questions, because no case can score a new question and a removed question must not come back. Every path still writes one log line per signal and the `outcome_fit clamped_bar` line.
- `CutFitResult` carries `clamped_lost`, the count of cases that must run that the refused clamped cut loses, and the fit report that the weekly pull request shows (`_build_pr_body`) names each point whose clamped cut missed the bar with its lost count, and tells for a point of `FIT_BAR_POINTS` that mode `on` refuses the written file. This is observable behavior: a cuts file whose `halves_passed` is false refuses mode `on`, and the pull request body is what a person reads.
- `docs/roadmap/decision-points.md` tells how a person fits a point by hand: the fit writes a refused clamped cut when it loses no more cases, the point stays `off` while `halves_passed` is false, and the previous cuts stay when the clamped cut loses more.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `decision-workflows`: the requirement `Per-run clamp` states the new rule for a refused clamped cut and the weekly convergence; the requirement `Fit bar gates mode on` gains the scenario of a cuts file that the refused clamp wrote; a new requirement states that the fit report names each refused clamped cut with its lost count.

## Impact

- `src/devops_cli/roadmap/outcome_fit.py`: `fit_point_cuts`, `CutFitResult`, `_build_pr_body`.
- `tests/roadmap/test_roadmap_outcome_fit.py`: the clamped-cut tests, a six-week test, a `check_modes` test and a report test.
- `docs/roadmap/decision-points.md`: the hand-fit steps of a point.
- No new dependency, no new setting, no change to a cuts file in the repository, no change to `check_modes`, to the clamp ratio or to the soft-cap fit.
- The change fits one pull request.

## Feasibility

**Premise verdict:** holds

Confirmed on the plan branch from `origin/main` (base `fcb2aec53`) with `uv 0.13.15`, by probes of `uv run python` against the functions of the tree:

- The premise of the issue is reproduced: `fit_point_cuts` on the 40-case fixture of `#11502` (previous `continue_below` 0.5, `flag_at` 0.9; 20 cases that must run, 4 at 0.35 and 16 at 0.9; 20 cases that must not run at 0.1) returns `source=default`, `halves_passed=False`, `changed=False` and `continue_below` 0.5 in each of 6 runs, and the log holds `outcome_fit clamped_bar point=brain.reference_relevance halves_passed=false lost=4 cases=40` in each run. The raw fit of the same cases is `Cut(continue_below=0.225, flag_at=0.35)`.
- With the rule that this change plans, the same probe over 6 runs gives `continue_below` 0.375 (lost 4, `halves_passed` false), 0.2812 (lost 0, true) and 0.225 (lost 0, true) for the first three runs, and 0.225 for the last three; the lost count never rises (4, 0, 0, 0, 0, 0).
- The rule has a real second case: a two-question fixture (20 cases that must run at `q1` 0.52 and `q2` 0.1, 20 cases that must not run at 0.52 and 0.05; previous cuts 0.5 and 0.5) fits `q1` 1.0 and `q2` 0.075, the clamp gives 0.625 and 0.375, and `evaluate_cuts` returns `lost=20` for the clamped cuts against `lost=0` for the previous cuts. Keeping the previous cuts there is a required branch, not a hypothetical one.
- `evaluate_cuts(fit_cases, {})` on the 40 cases returns `lost=20`, every case that must run, so a point with no previous cuts compares the clamped cut against that count.
- `check_modes` refuses mode `on` for a point of `FIT_BAR_POINTS` whose `report["halves_passed"]` is false (`decision_table.py:61-65`, `104`, `125-138`), which a test of `tests/roadmap/test_roadmap_decision_point.py:707-750` already asserts for a `halves_passed` false file.
- The set that the rule covers is every registered point: `uv run python -c "from devops_cli.roadmap.decision_table import POINT_CUTS, FIT_BAR_POINTS; print(len(POINT_CUTS), len(FIT_BAR_POINTS))"` prints `10 5`. Four of the ten hold a default `continue_below` of 0.5 and are the points the issue names: `alternatives.adr_conflict_asked` (`asks_rejected_option` 0.5), `brain.reference_relevance` (`off_need` 0.5), `docs.prose_claim` (`missing_implementation` 0.5) and `premise.verdict` (`premise_false` 0.5). No point is removed, restricted or allowlisted: each one gets the same rule in `fit_point_cuts`.
- `#11502` closed as completed, so the check that this change adjusts is in the merged tree; `#11556` is the open issue that asks for this change.

## Existing Tool Considered

No open tool covers the need. The alternatives check in the body of `#11556` (2026-12-25) records verdict `none`, `Tool: none found`: the need is an internal rule of an internal fit function, and the check it changes is `evaluate_cuts`, which the repository already holds. The change adds no dependency and no new library, and it deletes no internal code.

Cost to build what the issue asks by hand: about 40 lines of source and about 100 lines of tests, about 20k tokens and about 2 hours elapsed. Cost to keep and fix the same code as a library would need: none, because no library holds this rule.
