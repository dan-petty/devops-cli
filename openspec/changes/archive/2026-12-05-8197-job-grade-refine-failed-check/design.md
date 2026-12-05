# Design: Refine Failed Check Counts in Job Grades (#8197)

## Decisions

1. **Second list (`failed_checks`) beside `top_classes`**:
   - Keep `top_classes` (`ClassCount`) unchanged, including `none`, because form-check failures carry both `class=form_check` and `failed_1=<part>`.
   - Add `FailedCheckCount(check: str, attempts: int)` and `WorkflowGrade.failed_checks: list[FailedCheckCount]` (default empty list) populated for `job == "refine"`.
   - Sort `failed_checks` by `(-attempts, check)` with no cap (the check domain is bounded by `JobCheck` names and form parts).

2. **LogQL query (`GradeQueryKind.FAILED_CHECKS`)**:
   - Keep `_FIELDS` prefix (`job=... repo=... item=... result=... success=... class=... infra=...`) unchanged.
   - Filter `{lines} | roadmap_job="refine" | success="false" | infra="false" |~ " failed_1=\\S+ " | regexp \` failed_1=(?P<failed_1>\\S+) \` | keep roadmap_job, repo, failed_1, roadmap_job, success, infra` (or normalized `keep roadmap_job, repo, failed_1, success, infra`) and aggregate `sum by (roadmap_job, repo, failed_1) (count_over_time(...))`.

3. **Dashboard Panel and Documentation**:
   - Add `Refine: failed checks (7 d)` (`id: 81`, `type: bargauge`, `y: 131`) under the `Roadmap Job Success` row in `k8s/devops/dashboards/roadmap-service-telemetry.json`, starting with `RESULT_LINES`.
   - Fix the stale path in `docs/roadmap/job-success.md` from `k8s/devops/dashboards/devops-cli.json` to `k8s/devops/dashboards/roadmap-service-telemetry.json` and document the second list and panel.
