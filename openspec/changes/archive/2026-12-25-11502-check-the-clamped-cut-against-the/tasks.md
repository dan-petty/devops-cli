# Tasks

## 1. Check the clamped cuts against the bar

- [x] 1.1 Add the failing tests in `tests/roadmap/test_roadmap_outcome_fit.py`, in the style of the existing `_thresholds` and `_labelled_pairs` helpers:
  - the 40-case reproduction of #11502: previous cuts `continue_below` 0.5 and `flag_at` 0.9, 20 cases that must run (4 with answer 0.35 and 16 with answer 0.9) and 20 cases that must not run with answer 0.1; assert `fit_point_cuts` returns the previous cuts (`continue_below` 0.5, `flag_at` 0.9), `halves_passed` false, `changed` false, one log line that holds `halves_passed=false`, and `evaluate_cuts` on the 40 cases with the returned cuts gives `lost == 4`, the loss of the previous cuts;
  - the clamped cut that passes: previous cuts `continue_below` 0.8 and `flag_at` 0.95, 10 cases that must run at 0.72, 10 cases that must run at 0.95 and 20 cases that must not run at 0.1; assert `fit_point_cuts` returns `continue_below` 0.6 with `halves_passed` true and `changed` true, and `evaluate_cuts` on the returned cuts gives `lost == 0`;
  - one log line with `outcome_fit signal=` for each signal on the path that keeps the previous cuts and on the path that writes the clamped cuts
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_outcome_fit.py -k clamped` (the two cut tests fail before 1.2 and pass after it)
- [x] 1.2 Change `fit_point_cuts` in `src/devops_cli/roadmap/outcome_fit.py`: in the loop at line 451 collect each fitted and pinned cut's `_log_signal` arguments instead of logging them at once; after the loop run `clamped_score = evaluate_cuts(fit_cases, updated_cuts)` and, when `checker(clamped_score)` is false, write the log line `outcome_fit clamped_bar point=%s halves_passed=false lost=%d cases=%d` and return `_keep_default_cuts(point_name, previous_thresholds, n=n, window_days=window_days, halves_passed=False)`; write the collected signal lines only after the check passes. Leave `_clamp_value`, `_check_swapped_halves`, `decision_table.check_modes` and `_fit_held_job_data` as they are.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_outcome_fit.py`

## 2. Documents

- [x] 2.1 Change the `brain.reference_relevance` entry of `docs/roadmap/decision-points.md` (line 35): remove the sentence that `#10673` fits the cuts from the logged links, and state that `#10673` closed as not planned and the point stays `off`. Keep the `**Bar for `on`.**` line, which the catalogue test of `tests/roadmap/test_roadmap_decision_table.py:173` requires.
  - Verification: `$ uv run pre-commit run rumdl-check --all-files` then `$ uv run pytest -n 4 tests/roadmap/test_roadmap_decision_table.py` and `$ ! git grep -n "fits the cuts from the logged links" docs/`
- [x] 2.2 Confirm the change folder validates with its `decision-workflows` delta for `Per-run clamp`, which the pull request archives into `openspec/specs/decision-workflows/spec.md`
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/test_roadmap_outcome_fit.py -k clamped` in a checkout of the merged tree and post its summary line in one comment on #11502. The line shows the two clamped-cut tests pass, so the 40-case reproduction returns the previous cuts with `halves_passed` false and the clamped cut that meets the bar is written.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
