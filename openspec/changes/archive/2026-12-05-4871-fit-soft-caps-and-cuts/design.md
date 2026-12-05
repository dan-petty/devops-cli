# Design: Weekly Phase B outcome fit (#4871)

## Context

`decision_point.py` writes `decision` and `decision outcome` log lines and joins them with `decision_point.join`. `decision_fit.py` provides `fit_cuts`, `evaluate_cuts`, and `halves`. `job_grade.py` provides `wilson_interval` and `measure_grade`. `statsmodels.duration.survfunc.SurvfuncRight` supplies right-censored survival quantile estimation.

## Decisions

1. **Single module (`outcome_fit.py`)**: Reuse `job_grade.wilson_interval`, `job_grade.measure_grade`, `decision_point.parse_record`/`join`, and `decision_fit.fit_cuts`/`evaluate_cuts`/`halves` directly with zero duplicate statistical helpers.
2. **Soft-cap defaults data file (`soft_cap_defaults.json`)**: Store reviewed soft-cap values, defaults, ceilings, and `pinned` flags beside `alternatives_cuts.json` and `reference_relevance_cuts.json`.
3. **Pinned flag on `Cut` & `Thresholds`**: Support optional `pinned: bool = False` inside point cut JSON files so a pinned cut is never overwritten by a fit and logs `source="pinned"`.
4. **PR-only delivery**: Commit updated JSON files on a dedicated topic branch and open a draft pull request via `GitHubClient.create_draft_pull` (or fake PR writer in tests); never push to the default branch, and open no PR when under 80% or when no value changes.
