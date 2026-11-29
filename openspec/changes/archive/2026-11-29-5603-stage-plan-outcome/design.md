# Design

## Decisions
- Record `pulls: tuple[tuple[int, int], ...]` on `StageApplied` so `StageWriter` preserves `{item_number: plan_pr_number}` across `prepare`/`publish` and `_log_attempts` writes `plan=<n>` via `log_job_result(..., counts={..., "plan": pull_number})` for `StageResult.STAGED`.
- Keep `plan_grade_queries` untouched (preserving existing 15-query contracts and `test_job_grade_report.py`) and add `stage_plan_query` in `src/devops_cli/roadmap/plan_outcome.py` with `plan=(?P<plan>\S+)` and `by (plan)`.
- Implement pure deterministic `plan_outcome` and `plan_funnel` functions joining each implement result line to the latest `stage` `result=staged` line of the same repository and item at or before the implement timestamp, evaluating `BotPull` verdict labels (`verdict/fix-plan` -> `plan_needs_fix`, `verdict/discard-plan` -> `plan_discarded`), unmerged closed state (`PullState.CLOSED` -> `plan_closed`), plan-class stops (`outside_plan`, `plan_defect`, `tests_lost` with summed `tokens`), or successful delivery merge/exit-draft without failure signals.
- Wire optional `plan_outcome: PlanOutcomeSummary | None = None` on `WorkflowGrade` so JSON reports expose the funnel and `render_grade_report` prints `Plans that build <built>/<decided>` and `Failed implement tokens <tokens>`.

## Rejected alternatives
- **Adding extra LogQL metric queries into `plan_grade_queries`**: rejected because existing grade-report contract tests pin the exact 15 query keys returned by `plan_grade_queries`, and instant metric vectors grouped only by `plan` drop item timestamps needed when re-staging replaces an earlier plan.
- **Model evaluation of plan pull requests**: rejected because grading must stay deterministic from labels and result lines with zero model calls.
