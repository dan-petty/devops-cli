# Tasks

## 1. Write a safe refused clamped cut (behavior)

- [x] 1.1 Change the clamped-cut tests in `tests/roadmap/test_roadmap_outcome_fit.py`, in the style of the existing `_thresholds` and `_mixed_pairs` helpers, so that they state the new rule:
  - replace `test_clamped_cut_misses_bar_keeps_previous_cuts` (line 215) with a test on the 40-case fixture of `#11502` (previous `continue_below` 0.5 and `flag_at` 0.9, 20 cases that must run with 4 at 0.35 and 16 at 0.9, 20 cases that must not run at 0.1) that asserts `fit_point_cuts` returns `continue_below` 0.375 and `halves_passed` false, `changed` true, the log line `outcome_fit clamped_bar point=brain.reference_relevance halves_passed=false lost=4 cases=40`, and `evaluate_cuts` on the 40 cases with the returned cuts gives `lost == 4`, the same count as the previous cuts;
  - add a test of the clamped cut that loses more cases: a two-question fixture (`q1` and `q2`, previous `continue_below` 0.5 and `flag_at` 0.9 on both, 20 cases that must run at `q1` 0.52 and `q2` 0.1, 20 cases that must not run at `q1` 0.52 and `q2` 0.05) with `res.thresholds.cuts == prev.cuts`, `halves_passed` false, `changed` false, and the log line with `lost=20`;
  - add a test that runs `fit_point_cuts` 6 times on the 40-case fixture, each run taking the `thresholds` that the run before returned, and asserts `continue_below` 0.375, 0.2812, 0.225 for the first three runs, `halves_passed` false after the first run and true after the second and the third, and a lost count that never rises (`4, 0, 0, 0, 0, 0` from `evaluate_cuts` on the 40 cases);
  - update `test_clamped_paths_log_one_signal_line_per_signal` (line 302), whose first part uses the 40-case fixture and expects the kept-default signal line: assert the `source=fitted` line `value=0.3750` for that fixture, and take the kept-default path from the two-question fixture;
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_outcome_fit.py -k clamped` (the updated and new tests fail before 1.2 and pass after it)
- [x] 1.2 Change `fit_point_cuts` in `src/devops_cli/roadmap/outcome_fit.py`: in the `not checker(clamped_score)` branch at lines 477-491, keep the previous cuts with `_keep_default_cuts` when the clamped cuts lose more cases that must run or more of their weight than the previous cuts, or when the previous cuts hold a question that the records do not answer; otherwise log the collected signal lines and return the clamped cuts through the thresholds block at lines 501-521 with `"halves_passed": False` in `report`, `source="fitted"` and `changed` as the loop computed it. Extract the thresholds block into one local helper that takes `halves_passed` so the pass path and the refused-write path build the same `Thresholds`. Leave `_clamp_value`, `_check_swapped_halves`, `evaluate_cuts`, `decision_table.check_modes` and `_fit_held_job_data` as they are.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_outcome_fit.py -k clamped`
- [x] 1.3 Add a test in `tests/roadmap/test_roadmap_outcome_fit.py` that runs `fit_point_cuts` on the 40-case fixture, writes `res.thresholds.model_dump_json()` to a `tmp_path` file, and asserts `check_modes({"brain.reference_relevance": "on"}, {"brain.reference_relevance": path})` raises an error that names `brain.reference_relevance`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_outcome_fit.py -k refused_clamp_keeps_mode_on_refused`

## 2. Report a refused clamped cut in the fit report (behavior)

- [x] 2.1 Add a test in `tests/roadmap/test_roadmap_outcome_fit.py` that calls `_build_pr_body` of `devops_cli.roadmap.outcome_fit` with one `CutFitResult` whose `clamped_lost` is 4 and asserts the body holds `brain.reference_relevance` and `lost=4`, and a second test with `clamped_lost` `None` that asserts the body holds no `### Refused clamped cuts` section.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_outcome_fit.py -k refused`
- [x] 2.2 Add the field `clamped_lost: int | None = None` to `CutFitResult` in `src/devops_cli/roadmap/outcome_fit.py` (lines 96-105), pass it through `_keep_default_cuts` and the refused-write path of task 1.2, so the pass, pinned, floor and halves-failure paths leave it `None`; add the `### Refused clamped cuts` section to `_build_pr_body` (lines 637-673) after `### Updated cuts`, one line per result with `clamped_lost` set: `- \`<point>\`: lost=<n>, n=<n>, <state>`, with `<state>` `cut written with halves_passed=false` when the result has `changed`, else `previous cuts kept`. For a written cut of a point of `FIT_BAR_POINTS`, tell also that the point must leave `on` before the merge.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_outcome_fit.py -k refused`

## 3. Documents

- [x] 3.1 Change the hand-fit steps of `docs/roadmap/decision-points.md` (lines 117-119): state that `fit_point_cuts` writes the clamped cuts with `halves_passed` false when they lose no more cases that must run than the cuts that they replace, that it keeps the previous cuts when they lose more, and that a point runs in mode `on` only when `halves_passed` is true. Keep the sentence "Change the cuts file only when `halves_passed` is true." out; state instead that a point stays `off` while `halves_passed` is false and that the numbers go on the issue.
  - Verification: `$ uv run devops docs check` then `$ uv run pre-commit run rumdl-check --all-files` and `$ uv run pytest -n 4 tests/roadmap/test_roadmap_decision_table.py`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/test_roadmap_outcome_fit.py -k "clamped or refused"` in a checkout of the merged tree and post its summary line in one comment on #11556. The line shows the six-week test reaches `continue_below` 0.375, 0.2812 and 0.225, the worse clamped cut keeps the previous cuts, and the report test finds `lost=4`.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
