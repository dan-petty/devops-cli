# Design

## Decisions

- **The guard is in the incident job.** `evaluate_sloth_page_triggers` reads the native Sloth labels. The rule file does not change.
- **The count comes from the total query of the spec.** The spec is the one source of the SLI (`load_slo_specs`, `SloSpec.total_query`, `SloSpec.grouping`). The job sends the query with the window `28d` as an instant query, one time for each SLO, and only while a page alert of the SLO fires.
- **The page alert also needs `burn_rate_hours`.** Trigger 1 of `docs/guidelines/sre.md` asks for 1 hour or more. The count alone does not protect a row such as `onboard`: 1 run each 14,460 s is about 167 runs in 28 days. The alert of 1 failed run ends in 30 minutes or less, because its short windows are 5 and 30 minutes.
- **A failed count fails the run late.** The job files the other signals and then raises, so a Prometheus that the pod cannot reach does not stop the incident of a critical alert.

## Rejected alternatives

- **`severity: critical` on the Sloth page alerts.** Rejected by the owner decision on #10320: trigger 3 of `_evaluate_single_alert` has no event guard.
- **A 20-event guard in the alert rules.** Rejected: `docs/guidelines/sre.md` keeps the Sloth alerts native, and #10066 removed the hand-written guard.
- **A recording rule of the event count, added by `slo_render.py`.** Rejected: it adds a rule that Sloth does not generate (rule SRE2 of `docs/guidelines/sre.md`), and Prometheus would run a 28-day query for each SLO at each evaluation.
- **The count from `read_slo_budgets`.** Rejected: it gives one sum for each repository, and the guard needs the series of the alert, such as one `row`. It also needs a checkout (`src/devops_cli/roadmap/error_budget.py`), which the CronJob does not have.
