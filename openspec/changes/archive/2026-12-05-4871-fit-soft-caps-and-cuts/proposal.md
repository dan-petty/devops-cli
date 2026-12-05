# Proposal: Fit soft-cap values and cuts from measured outcomes (#4871)

## Why

Phase B of the owner rule tunes a job's soft-cap values, per-code fix rates, and decision-point cuts from measured performance once that job holds Grade 80 (`JobGrade.ACCEPTABLE`) or better. Until now those values remained seed defaults.

## What Changes

- Add `src/devops_cli/roadmap/outcome_fit.py` implementing weekly Phase B calibration:
  - Joins `decision` and `decision outcome` records over 14 days (widening to 28 days when fewer than 30 labelled outcomes exist).
  - Fits decision-point cuts via `decision_fit.fit_cuts`, enforcing the ADR 0020/0044 bar (`>= 30` cases, `>= 10` per label, swapped held-out halves via `decision_fit.halves` + `evaluate_cuts`).
  - Fits 0.95 soft-cap values via `statsmodels.duration.survfunc.SurvfuncRight` with cap-stopped runs right-censored when `n >= 59`.
  - Refits per-code Wilson fix rates solely via `job_grade.wilson_interval`.
  - Enforces a 25% per-run clamp, `pinned` overrides in cuts/defaults data files, reviewed hard ceilings (proposing ceiling increases only in PR text), and the 80% held-grade gate via `job_grade.measure_grade` (leaving losing-hold jobs at their last values in `rule` mode).
  - Emits one structured log line per signal (`value`, `source`, `n`, `window`) and delivers data-file updates via a topic-branch draft pull request (never pushing to default branch).
- Add `pinned: bool = False` on `Cut` and `Thresholds` in `src/devops_cli/roadmap/decision_step.py`.
- Add `src/devops_cli/roadmap/soft_cap_defaults.json` holding soft-cap defaults, ceilings, and pin flags.

## Capabilities

### Modified Capabilities
- `decision-workflows`: Add Phase B weekly outcome-fit calibration requirements.
