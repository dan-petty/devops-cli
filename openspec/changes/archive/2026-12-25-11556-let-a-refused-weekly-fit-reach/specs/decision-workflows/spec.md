# Spec Delta: decision-workflows

## MODIFIED Requirements

### Requirement: Per-run clamp
A fitted value SHALL move at most 25% from its previous value in one run. For the cuts of a decision point, the fit SHALL check the cuts after the clamp against the point's bar with `evaluate_cuts` on all labelled fit cases. When they miss the bar, the fit SHALL report `halves_passed` false and write one log line. It SHALL write those cuts when they lose no more cases that must run, and no more weight, than the previous cuts, else keep the previous cuts.

#### Scenario: A fit jump of 60%
- **WHEN** A fixture produces a fitted value 60% above the previous value.
- **THEN** The fit writes the previous value times 1.25 and writes a log line for the clamp.

#### Scenario: The clamped cut misses the bar
- **WHEN** A fixture holds previous cuts `continue_below` 0.5 and `flag_at` 0.9, 20 cases that must run (4 at 0.35 and 16 at 0.9) and 20 cases that must not run at 0.1, so that the raw cut of 0.225 clamps to 0.375 and loses 4 cases that must run while the previous cut loses 4.
- **THEN** The fit writes the clamped cuts with `continue_below` 0.375, reports `halves_passed` false and `changed` true, and writes one log line that names the failed clamp check with `lost=4`.

#### Scenario: The clamped cut misses the bar and loses more cases
- **WHEN** A fixture holds two questions with previous cuts `continue_below` 0.5 and `flag_at` 0.9 on both, 20 cases that must run at `q1` 0.52 and `q2` 0.1 and 20 cases that must not run at `q1` 0.52 and `q2` 0.05, so that the clamped cuts 0.625 and 0.375 lose 20 cases that must run while the previous cuts lose none.
- **THEN** The fit keeps the previous cuts, reports `halves_passed` false and `changed` false, and writes one log line that names the failed clamp check with `lost=20`.

#### Scenario: The clamped cut misses the bar and loses more weight
- **WHEN** A fixture holds two questions with previous cuts `continue_below` 0.5, and the clamped cuts lose 10 cases of weight 5 while the previous cuts lose 10 other cases of weight 1.
- **THEN** The fit keeps the previous cuts and reports `changed` false.

#### Scenario: The previous cuts and the records hold other questions
- **WHEN** The previous cuts hold a question that the records do not answer, or the records answer a question that the previous cuts do not hold, and the clamped cuts miss the bar.
- **THEN** The fit keeps the previous cuts, reports `halves_passed` false and `changed` false, and stops with no error.

#### Scenario: The clamped cut meets the bar
- **WHEN** A fixture holds previous cuts `continue_below` 0.8 and `flag_at` 0.95, 20 cases that must run (10 at 0.72 and 10 at 0.95) and 20 cases that must not run at 0.1, so that the raw cut of 0.41 clamps to 0.6 and loses no case that must run.
- **THEN** The fit writes the clamped cuts, reports `halves_passed` true and `changed` true, and the clamped cuts lose no case that must run.

#### Scenario: Six weekly fits reach the correct cut
- **WHEN** A test runs the fit 6 times on the 40-case fixture of the scenario `The clamped cut misses the bar`, each run taking the cuts that the run before returned.
- **THEN** `continue_below` is 0.375 after the first run, 0.2812 after the second and 0.225 after the third, `halves_passed` is false after the first run and true after the second and the third, and no run writes cuts that lose more cases that must run than the cuts that the run before wrote.

### Requirement: Fit bar gates mode on
Before a fit-bar-gated point (such as `brain.reference_relevance`) can run in mode `on`, its cuts file SHALL satisfy the fit bar: at least `30` labelled outcomes, at least `10` cases per label, and a passing halves evaluation (`report` with passing halves metrics). No default constant cut SHALL substitute for fitted cuts. Both `check_modes` at settings load and `ResolverChain` at runtime SHALL refuse or block `on` activation without fitted cuts meeting the fit bar.

#### Scenario: Unfitted or undersized cuts fail the fit bar for mode on
- **WHEN** `check_modes` checks `{"brain.reference_relevance": "on"}` with a missing file, fewer than `30` cases, fewer than `10` per label, or a failed halves report
- **THEN** `check_modes` refuses the configuration with an error naming the point

#### Scenario: Fitted cuts meeting the fit bar pass
- **WHEN** a cuts file has at least `30` cases, at least `10` per label, and passing halves evaluation in `report`
- **THEN** `Thresholds.fit_bar_problems()` returns `[]`

#### Scenario: A refused clamped cut keeps mode on refused
- **WHEN** a test runs the fit on the 40-case fixture of the scenario `The clamped cut misses the bar`, writes the thresholds that it returned to a cuts file, and calls `check_modes` with `{"brain.reference_relevance": "on"}` and that file
- **THEN** the cuts file reports `halves_passed` false and `check_modes` raises an error that names the point

## ADDED Requirements

### Requirement: Refused clamped cut is named in the fit report
The fit report that the weekly pull request shows SHALL name each point whose cuts after the clamp missed the fit bar, with the count of the cases that must run that those cuts lose. When the fit writes such cuts for a point of `FIT_BAR_POINTS`, the report SHALL tell that mode `on` refuses the file and that the point must leave `on` before the merge.

#### Scenario: One refused clamped cut in the report
- **WHEN** a test builds the fit report from a cut result whose cuts after the clamp missed the bar and lost 4 cases that must run.
- **THEN** the report text names the point and holds `lost=4`.

#### Scenario: A written refused cut of a gated point
- **WHEN** a test builds the fit report from a written refused cut of `brain.reference_relevance` and one of `refine.max_tries`, which is not in `FIT_BAR_POINTS`
- **THEN** only the line of `brain.reference_relevance` tells to take the point out of `on` before the merge
