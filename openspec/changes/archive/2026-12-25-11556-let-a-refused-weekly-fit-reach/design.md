# Design

## Context

See `proposal.md` for the problem. The facts that shape the design, each with its proof from a probe of the plan run (`uv run python` on the plan branch, base `fcb2aec53`):

- `fit_point_cuts` (`src/devops_cli/roadmap/outcome_fit.py:378-521`) checks the swapped halves at `outcome_fit.py:431`, fits the raw cuts at `outcome_fit.py:448`, clamps each cut with `_clamp_value` at `outcome_fit.py:460-474` (ratio `CONST_ROADMAP_FIT_CLAMP_RATIO` 0.25, `src/devops_cli/config/constants.py:6507`), then evaluates the clamped cuts with `evaluate_cuts(fit_cases, updated_cuts)` at `outcome_fit.py:476` and, when `checker(clamped_score)` is false, writes `outcome_fit clamped_bar point=%s halves_passed=false lost=%d cases=%d` (`outcome_fit.py:478-484`) and returns `_keep_default_cuts(..., halves_passed=False)` at `outcome_fit.py:485-491`.
- Probe of the 40-case fixture of `#11502` (previous `continue_below` 0.5, `flag_at` 0.9; 20 cases that must run, 4 at 0.35 and 16 at 0.9; 20 cases that must not run at 0.1): `fit_cuts` gives `Cut(continue_below=0.225, flag_at=0.35)`; `evaluate_cuts` gives `lost=4` for 0.5, `lost=4` for 0.375, `lost=0` for 0.2812 and `lost=0` for 0.225; 6 runs of `fit_point_cuts` return `continue_below` 0.5 every time with `source=default`, `halves_passed=False`, `changed=False`.
- Probe of the same 6 runs with the rule of this change (clamp, compare `lost`, write when no more): `continue_below` is 0.375, 0.2812, 0.225, 0.225, 0.225, 0.225, the lost count is 4, 0, 0, 0, 0, 0, and `halves_passed` is false after the first run and true after each later run. `round(0.375 * 0.75, 4)` is 0.2812, the value in the table of the issue.
- Probe of the worse case: two questions `q1` and `q2`, previous cuts `continue_below` 0.5 and `flag_at` 0.9 on both, 20 cases that must run at `q1` 0.52 and `q2` 0.1, and 20 cases that must not run at `q1` 0.52 and `q2` 0.05. `fit_cuts` gives `q1` 1.0 and `q2` 0.075; the clamp gives 0.625 and 0.375; `evaluate_cuts` gives `lost=20` for the clamped cuts and `lost=0` for the previous cuts; today the fit writes the clamped cuts with `halves_passed=True`.
- `evaluate_cuts(fit_cases, {})` on the 40 cases returns `lost=20`: `_caught` (`src/devops_cli/roadmap/decision_fit.py:50-52`) is false for every case when the cut mapping is empty.
- `_keep_default_cuts` (`outcome_fit.py:350-376`) returns the previous thresholds with `source="default"`, `halves_passed` as given and `changed=False`, and logs each previous cut with `_log_signal`.
- `_fit_held_job_data` (`outcome_fit.py:705-724`) writes the cuts file only when `res.changed` at `outcome_fit.py:720-724`, and `run_weekly_outcome_fit` opens a pull request only when `changed_files` or `proposed_ceilings` is not empty (`outcome_fit.py:825`). The body of that pull request comes from `_build_pr_body` (`outcome_fit.py:637-673`), which today lists changed cuts, changed soft values and proposed ceilings only.
- `OutcomeFitStepResult.changed_cuts` (`src/devops_cli/roadmap/steps/outcome_fit.py:262`) is a tuple of point names with no lost count.
- `check_modes` refuses mode `on` for a point of `FIT_BAR_POINTS` when `_halves_passed(report)` (`src/devops_cli/roadmap/decision_table.py:61-65`) is false, through `fit_bar_problems_from_data` (`decision_table.py:75-108`) at `decision_table.py:125-138`; `tests/roadmap/test_roadmap_decision_point.py:707-750` asserts that refusal for a `halves_passed` false file.
- 10 points are in `POINT_CUTS` and 5 in `FIT_BAR_POINTS`; the 4 points that the issue names hold a default `continue_below` of 0.5 (`src/devops_cli/roadmap/adr_conflict_asked_cuts.json`, `references/reference_relevance_cuts.json`, `steps/docs_audit_prose_claim_cuts.json`, `steps/premise_cuts.json`).
- `docs/roadmap/decision-points.md:117-119` tells a person to call `fit_point_cuts` and to change the cuts file only when `halves_passed` is true.

## Goals / Non-Goals

**Goals:**

- A point whose correct cut is more than 25% from its previous cut reaches that cut in some weeks.
- No run writes cuts that lose more cases that must run than the cuts that they replace.
- The fit report names each point whose clamped cut missed the bar, with the count of its lost cases.
- Mode `on` stays refused while the written cuts report `halves_passed` false.

**Non-Goals:**

- No change to `_clamp_value`, the 25% ratio, `fit_cuts`, `_check_swapped_halves`, `evaluate_cuts`, `check_modes` or `decision_table.py`.
- No change to the soft-cap fit, the held-grade gate, the window of the fit or the shape of the cuts file.
- No change to a cuts file in the repository.
- No new field of the step JSON output.

## Decisions

- **Compare the lost cases of the clamped cuts with the lost cases of the previous cuts, with `evaluate_cuts` on the same `fit_cases`.** In `fit_point_cuts`, after `clamped_score = evaluate_cuts(fit_cases, updated_cuts)` (`outcome_fit.py:476`) and inside the `not checker(clamped_score)` branch: score the previous cuts with `evaluate_cuts`; when the clamped cuts have no higher `CutScore.lost` and no higher `CutScore.lost_weight` (`decision_fit.py:35-42`), write the clamped cuts; else keep the previous cuts with `_keep_default_cuts`. The function `_loses_no_more` makes this comparison.
  - The count is compared on the fit cases that the run fitted on, the same cases that `clamped_score` counts, so the two numbers describe one set of cases.
  - With no previous cuts, `previous_lost` is every case that must run (probe: 20 of 40), so the first clamped cut of a point is written unless it loses every case that must run. A written cut with `halves_passed` false keeps mode `on` refused and still lets shadow mode collect data, which is the purpose of the fit bar.
- **The refused clamp path builds the same `Thresholds` as the pass path, with `halves_passed` false.** Extract the block that builds `next_thresholds` and `CutFitResult` at `outcome_fit.py:501-521` into one local helper inside `fit_point_cuts` that takes `halves_passed` and `clamped_lost`, so the pass path, the refused-write path and `_keep_default_cuts` state one value each. The refused-write path logs the collected signal lines like the pass path, because it writes the clamped value that those lines name (`One log line per signal`, `openspec/specs/decision-workflows/spec.md:356`); the keep path logs the previous cuts through `_keep_default_cuts` as today.
  - `changed` keeps its meaning: `prev_cut is None or updated != prev_cut`. A refused clamped cut that equals the previous cuts changes no file, and the report line says that the previous cuts stay.
  - `source` is `fitted` for a written clamped cut, also when the bar failed, because the cuts came from the fit and not from the default; the bar state is in `halves_passed`, which is what `check_modes` reads.
- **`CutFitResult` carries the lost count of a refused clamped cut.** Add `clamped_lost: int | None = None` to `CutFitResult` (`outcome_fit.py:96-105`). The refused-write path sets it to `clamped_score.lost`; the keep path sets it through `_keep_default_cuts`; the pass path, the pinned path, the floor paths and the halves-failure path leave it `None`. A field with a default keeps every existing call site (`_keep_default_cuts`, the pinned return, the pass return) valid.
  - Rejected: read the count from `thresholds.report`. The keep path returns the previous `Thresholds` object and writes no report, so a report field would lose the keep case, which is the case where the refusal is the whole outcome.
  - Rejected: count on `OutcomeFitStepResult`. `changed_cuts` there is a tuple of names (`steps/outcome_fit.py:262`), it does not say whether the bar failed, and the weekly pull request opens without the step in the loop.
- **The report section sits in `_build_pr_body`.** Add a `### Refused clamped cuts` section after `### Updated cuts`, with one list item per result whose `clamped_lost` is not `None`: the point name in backticks, then `lost=<clamped_lost>`, `n=<n>`, and the state that `_refused_state` gives: `previous cuts kept` when no cut changed, else `cut written with halves_passed=false`. For a point of `FIT_BAR_POINTS`, the state also tells to take the point out of `on` before the merge.
  - The text holds `lost=<n>` so a test reads the count from the report, as it reads `lost=` from the log line at `outcome_fit.py:479`.
  - A point whose refused clamped cut was written changes a file, so `changed_files` is not empty and the weekly pull request opens (`outcome_fit.py:825`); the refusal then reaches a person instead of only the log.
- **The hand-fit steps of `docs/roadmap/decision-points.md` state the new rule.** At lines 117-119, `fit_point_cuts` now checks the clamped cuts and writes them when they lose no more cases and no more weight, keeping the previous cuts when they lose more; a point stays `off` while `halves_passed` is false, so the instruction "Change the cuts file only when `halves_passed` is true" becomes "A point runs in mode `on` only when `halves_passed` is true; record the numbers on the issue while it is false".

## Rejected alternatives

- **Do not clamp a move that lowers `continue_below` (the second design of the issue).** Evidence: the 25% rule is a requirement in its own right (`openspec/specs/decision-workflows/spec.md:299-300`, "A fitted value SHALL move at most 25% from its previous value in one run"), and that option removes the clamp for one direction, so a single run could jump a cut from 0.9 to 0.05 on noisy data. It also writes no loss count and adds no report, so the two other expected results of `#11556` ("No run writes a cut that loses more cases that must run than the cut that it replaces", "The report of the fit names each point whose clamped cut was refused") would stay open.
- **Remove the clamped-bar check that `#11502` added and write the clamped cuts with `halves_passed` true.** Evidence: the probe shows the clamped cut of `#11502` loses 4 cases that must run while the raw cut loses none, and today a clamped cut that loses 20 of 40 cases would be written as `halves_passed=True`. That is the defect that `#11502` closed.
- **Compare on `lost_weight` only.** Evidence: `CutScore` holds both (`decision_fit.py:35-42`), and the issue asks for a count of lost cases. A weight comparison alone would let a cut with more lost cases pass when their weights are low. The count alone is not sufficient: with equal counts, a clamped cut could lose cases of weight 5 for cases of weight 1. So the fit compares the two.
- **Report the refusal only in the log line, which already exists.** Evidence: the log line is at `outcome_fit.py:479`, and the issue states that only it shows the refusal, with `changed_cuts` of the step empty (`steps/outcome_fit.py:262`). A log line in a Job is not the report that the weekly pull request shows.
- **Raise the number of weekly runs or shorten the window instead.** Evidence: the 6-run probe returns 0.5 every run, so time alone does not break the loop; the loop ends only when a refused clamped cut is written.

## Risks / Trade-offs

- **A point whose previous cuts already fail the bar** now gets `halves_passed` false written for the clamped cut that replaces them, when that cut loses no more cases. That is the true state of the data. For a point of `FIT_BAR_POINTS` that is `on`, the settings refuse the file, and each command that loads them stops. So the report tells to take the point out of `on` before the merge. `check_modes` does not check the other points, so mode `on` uses the written cuts there. They lose no more than the cuts that they replace.
- **A question that is new in the cuts file, or that the point removed,** differs from the older records. `evaluate_cuts` cannot score a question with no answer, and a removed question must not come back. When the clamped cuts miss the bar, the fit keeps the previous cuts until the records answer each question. When they pass the bar, the fit writes only the questions that the records answer, as before this change.
- **A refused clamped cut that is kept with no other change opens no pull request.** `run_weekly_outcome_fit` opens one only when `changed_files` or `proposed_ceilings` is not empty (`outcome_fit.py:825`), so the refusal of that week reaches only the log. The next week retries the same move, and a later change of the data or of another point opens the pull request.
- **The first fit of a point with no previous cuts** writes the clamped cut with `halves_passed` false when the raw cut loses cases after the clamp. Shadow runs then use a cut that the bar refuses; `check_modes` keeps `on` refused.

## Open Questions

- None.
