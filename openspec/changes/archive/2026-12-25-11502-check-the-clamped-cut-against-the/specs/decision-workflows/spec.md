# Spec Delta: decision-workflows

## MODIFIED Requirements

### Requirement: Per-run clamp
A fitted value SHALL move at most 25% from its previous value in one run. For the cuts of a decision point, the fit SHALL check the value after the clamp against the point's bar with `evaluate_cuts` on all labelled fit cases. When the value after the clamp misses the bar, the fit SHALL keep the previous cuts, report `halves_passed` false and `changed` false, and write one log line for the failed clamp check.

#### Scenario: A fit jump of 60%
- **WHEN** A fixture produces a fitted value 60% above the previous value.
- **THEN** The fit writes the previous value times 1.25 and writes a log line for the clamp.

#### Scenario: The clamped cut misses the bar
- **WHEN** A fixture holds previous cuts `continue_below` 0.5 and `flag_at` 0.9, 20 cases that must run (4 at 0.35 and 16 at 0.9) and 20 cases that must not run at 0.1, so that the raw cut of 0.225 clamps to 0.375 and skips 4 cases that must run.
- **THEN** The fit writes the previous cuts, reports `halves_passed` false and `changed` false, and writes a log line that names the failed clamp check.

#### Scenario: The clamped cut meets the bar
- **WHEN** A fixture holds previous cuts `continue_below` 0.8 and `flag_at` 0.95, 20 cases that must run (10 at 0.72 and 10 at 0.95) and 20 cases that must not run at 0.1, so that the raw cut of 0.41 clamps to 0.6 and skips no case that must run.
- **THEN** The fit writes the clamped cuts, reports `halves_passed` true and `changed` true, and the clamped cuts skip no case that must run.
