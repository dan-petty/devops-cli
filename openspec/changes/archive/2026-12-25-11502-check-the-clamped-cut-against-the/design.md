# Design

## Context

See `proposal.md` for the problem. The facts that shape the design, each with its proof in the plan run:

- `fit_point_cuts` (`src/devops_cli/roadmap/outcome_fit.py:378-510`) checks the swapped halves with `_check_swapped_halves` at line 431, which calls `evaluate_cuts(second_cases, fit_cuts(first_cases))` and `evaluate_cuts(first_cases, fit_cuts(second_cases))` (`outcome_fit.py:344-345`). It then fits the raw cuts at line 448 and clamps each cut with `_clamp_value` at lines 465-470 (`outcome_fit.py:301-327`, ratio `CONST_ROADMAP_FIT_CLAMP_RATIO`). No `evaluate_cuts` call runs between the clamp and the returned `CutFitResult` at line 502.
- Probe on the 40 cases of #11502 (`uv run python -c` in the plan run): `fit_cuts` returns `Cut(continue_below=0.225, flag_at=0.35)` with `CutScore(cases=40, skipped=20, lost=0, lost_weight=0)`; with previous `continue_below` 0.5, `_clamp_value` writes 0.375 and `evaluate_cuts` on the clamped `off_need` cut returns `CutScore(cases=40, skipped=24, lost=4, lost_weight=4)`; `fit_point_cuts` returns `halves_passed=True`, `changed=True`.
- Probe on a clamped cut that still passes: previous `continue_below` 0.8 and `flag_at` 0.95, 20 must-run cases (10 at 0.72, 10 at 0.95) and 20 must-not-run at 0.1. `fit_cuts` returns `continue_below` 0.41; `_clamp_value` writes 0.6; `evaluate_cuts` on the clamped cut returns `lost=0`; `fit_point_cuts` returns `halves_passed=True`, `changed=True`.
- `_keep_default_cuts` (`outcome_fit.py:350-375`) returns the previous thresholds with `source="default"`, `halves_passed` as given and `changed=False`, and logs each previous cut with `_log_signal`.
- `_default_bar` (`outcome_fit.py:330-332`) passes when `score.lost == 0`; `evaluate_cuts(cases, cuts)` (`src/devops_cli/roadmap/decision_fit.py:132-137`) takes a `Mapping[str, Cut]` and counts the cases whom no `continue_below` cut catches.
- `_fit_held_job_data` writes the cuts file only when `res.changed` (`outcome_fit.py:696-709`), and `check_modes` refuses mode `on` for a point of `FIT_BAR_POINTS` when `report["halves_passed"]` is not `True` (`src/devops_cli/roadmap/decision_table.py:61-65`, `104`, `125-138`).
- The existing tests of the fit assert log text with `"halves_passed=false" in r.message` (`tests/roadmap/test_roadmap_outcome_fit.py:196`).

## Goals / Non-Goals

**Goals:**

- The cuts that `fit_point_cuts` writes meet the point's bar on the labelled fit cases, and `halves_passed` true states that the written cuts passed.
- A clamped cut that misses the bar keeps the previous cuts, with `halves_passed` false, `changed` false and one log line.
- A clamped cut that still meets the bar is written as before.

**Non-Goals:**

- No change to `_clamp_value`, the clamp ratio, `fit_cuts`, the swapped-halves check or `evaluate_cuts`.
- No change to `check_modes`, to `decision_table.py` or to the weekly fit caller.
- No change to a cuts file that is already in the repository, including `reference_relevance_cuts.json`.
- No change to the fit or the bar of the soft-cap values.

## Decisions

- **Check the clamped cuts with `evaluate_cuts` and the same `bar_fn`.** In `fit_point_cuts`, after the loop that builds `updated_cuts` and before `fit_day` at `outcome_fit.py:486`, add one check:
  `clamped_score = evaluate_cuts(fit_cases, updated_cuts)` and, when `not checker(clamped_score)`, write the log line and `return _keep_default_cuts(point_name, previous_thresholds, n=n, window_days=window_days, halves_passed=False)`. `checker` is the `bar_fn` argument or `_default_bar`, the same function that gated the halves at line 430. The check runs on every path that reaches the clamp, also when `changed` is false, so `halves_passed` true never describes previous cuts that fail the bar.
  - The check compares the clamped `Cut` values that are written, not the raw cuts: three cuts per question exist (`raw_cuts`, the clamped `updated_cuts`, and the previous cuts), and `updated_cuts` is the one that is serialised.
  - The log line is `outcome_fit clamped_bar point=%s halves_passed=false lost=%d cases=%d`, at the same `logger.info` level as the held-out line at `outcome_fit.py:432-438`, so a test and a run read the failed point, the lost count and the case count from it.
  - `_keep_default_cuts` gives the result `source="default"`, the previous thresholds, `halves_passed=False` and `changed=False`, which is the shape the existing halves failure returns at `outcome_fit.py:439-446`. The weekly fit then writes no file and the result states why.
- **The fitted signal lines move after the clamped check.** The loop at `outcome_fit.py:451-484` currently writes `_log_signal` for each fitted and pinned cut before the clamp result is known. Collect each `(signal, value, source, clamped)` tuple in the loop and call `_log_signal` for all of them only after `checker(clamped_score)` passes. A failed check then writes only the lines of `_keep_default_cuts`, and every path writes one line per signal, as the requirement `One log line per signal` states.
  - The clamp lines of `_clamp_value` stay where they are: they record what the clamp did, not a value that was written.
- **A clamped cut is not an error in itself.** The second probe (`continue_below` 0.41 clamped to 0.6, `lost=0`) shows a clamp that moves a cut toward the previous value and still meets the bar. So the change rejects a cut by the bar and never by the clamp flag `c_clamped`. Rejected: reject every cut that `_clamp_value` changed. Evidence: the probe returns `lost=0` and `halves_passed=True` for such a cut, and the weekly fit would then ignore the 25 % clamp that exists to bound a single run's move.
- **Rejected: keep the raw-cut halves check only.** Evidence: the probe of #11502 returns `halves_passed=True` with `continue_below` 0.375 and `CutScore(cases=40, skipped=24, lost=4, lost_weight=4)`, while the raw cut 0.225 scores `lost=0`. The clamp at `outcome_fit.py:465-470` is the step that loses the 4 cases, and nothing after it reads the bar.
- **Rejected: re-check the swapped halves with the clamped cuts.** Evidence: `_check_swapped_halves` (`outcome_fit.py:344-345`) fits each half again with `fit_cuts(first_cases)` and `fit_cuts(second_cases)`, so it evaluates cuts that are not the clamped cuts, and it cannot evaluate one set of clamped cuts on the whole case set. The issue asks for the bar with `evaluate_cuts` on the labelled cases.
- **Rejected: guard in `check_modes` or in `_fit_held_job_data`.** Evidence: `check_modes` reads only `report["halves_passed"]` of the cuts file (`decision_table.py:61-65`, `104`), and `_fit_held_job_data` writes the file when `res.changed` (`outcome_fit.py:705-709`). A guard there would refuse a settings load for a wrong fit result and would leave `fit_point_cuts` reporting `halves_passed=True` for cuts that skip cases that must run. The issue names the check in `fit_point_cuts`.
- **The spec and the document carry the behavior.** The delta edits the requirement `Per-run clamp` of `openspec/specs/decision-workflows/spec.md` (lines 299-304) with MODIFIED, keeps its scenario `A fit jump of 60%`, and adds the two scenarios of the probes above, so a test under `tests/` can assert each. `docs/roadmap/decision-points.md:35` drops the sentence "`#10673` fits the cuts from the logged links." and states that `#10673` closed as not planned and the point stays `off`; the `**Mode now.**` bullet stays `off`.

## Risks / Trade-offs

- **A point whose previous cuts already fail the bar** now gets `halves_passed` false from every run, also when the clamped cuts equal the previous cuts. That is the true state of the file: the previous cuts skip cases that must run on the present labelled data. The message names the lost count, and an operator can see that the default cuts are the problem.
- **A point near the clamp boundary can stop changing.** When the raw cut lies outside the 25 % window and the value at the window edge misses the bar, the point keeps its previous cuts until the raw cut moves inside the window or the data changes. The log line names the loss, so the weekly fit and the issue record show it.
- **The fitted-start value near the window edge keeps its old flag cut.** `_clamp_value` clamps `flag_at` too (`outcome_fit.py:468-470`); the bar reads `continue_below` only (`decision_fit.py:134`), as it does for the swapped-halves check. No new risk.

## Open Questions

- None.
