# Proposal: Report failed refine check counts in job grades (#8197)

## Why

The refine result line writes each failed check name in `failed_<n>` (#8176), including `class=none` checks (`missing_source`, `judge_refused`, `dependencies`, `investigation_stopped`, `unanswered_question`) and form check parts (`acceptance_criteria.0.then`). Because `devops roadmap eval grades` and the `Roadmap Job Success` dashboard row read only `class=`, `none` appears as a top failure class of `refine` without showing which checks failed.

## What Changes

- Add `FailedCheckCount` and `WorkflowGrade.failed_checks` (plus `GradeQueryKind.FAILED_CHECKS`) to `src/devops_cli/roadmap/job_grade_report.py` to query and count all `failed_1` values on `job=refine`, `success=false`, `infra=false` lines with no cap.
- Add `grades_failed_checks` to `src/devops_cli/lang/en/messages.py` and render the second `Failed checks:` list beside `Failure classes:` in `render_grade_report`, keeping `_FIELDS` order unchanged.
- Add panel `Refine: failed checks (7 d)` to the `Roadmap Job Success` row of `k8s/devops/dashboards/roadmap-service-telemetry.json`.
- Update `docs/roadmap/job-success.md` to name `k8s/devops/dashboards/roadmap-service-telemetry.json` and document where the report and dashboard show the failed checks.
- Add tests in `tests/roadmap/test_job_grade_report.py`.

## Capabilities

### Modified Capabilities
- `roadmap-job-grades`: grade report counts `failed_1` values of `refine` failures with `infra=false` in a second list beside top failure classes and the dashboard row `Roadmap Job Success` displays them.

## Impact

- Affected code: `src/devops_cli/roadmap/job_grade_report.py`, `src/devops_cli/lang/en/messages.py`.
- Affected manifests: `k8s/devops/dashboards/roadmap-service-telemetry.json`.
- Affected docs: `docs/roadmap/job-success.md`.
- Affected tests: `tests/roadmap/test_job_grade_report.py`.
