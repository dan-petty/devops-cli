# Proposal: #9542

## Why

The job grades, the Loki recording rules and the dashboard `Roadmap Service Telemetry` read the result lines with the selector `{namespace="devops", container=~"service|stage|prepare|publish"}` (`RESULT_LINE_SELECTOR` in `src/devops_cli/roadmap/job_grade_report.py`). The scheduled steps `grade_check`, `docs_audit` and `pages_health` run in Argo `container:` templates, and Argo names that container `main`. So the grade skips their lines (#9542). Measured in Loki on 2026-12-12 over 24 hours: container `main` holds 19 result lines (1 `grade_check` `failed`, 9 `docs_audit` `planned`, 8 `pages_health` `planned` and 1 `pages_health` `failed`), each in its own pod, and `devops roadmap eval grades` gives no row for `grade_check` and `pages_health`.

## What Changes

- `RESULT_LINE_SELECTOR`, the six recording rules of `k8s/devops/monitoring/loki-rules-values.yaml` and the twelve result-line queries of `k8s/devops/dashboards/roadmap-service-telemetry.json` add the container `main`.
- The containers `agent` and `runner` stay out, because their logs hold the output of tests, which can copy a result line. The `failed` line of a failed `agent` phase of a docs-audit Job stays uncounted, and `docs/roadmap/job-success.md` says so, as the issue allows.
- A test pushes a `grade_check` and a `pages_health` line in `main`, and a copy of each in `agent` and `runner`, and asserts one attempt for each job. A second test asserts that the rules and the panels start with the selector of the report.
- `docs/roadmap/job-success.md`, the table of `job_result.py` and the comment of the constant name the new container.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-job-grades`: the requirement for the containers of the query adds `main`.

## Impact

- `src/devops_cli/roadmap/job_grade_report.py`, `src/devops_cli/roadmap/job_result.py`, `k8s/devops/monitoring/loki-rules-values.yaml`, `k8s/devops/dashboards/roadmap-service-telemetry.json`.
- `tests/roadmap/test_job_grade_report.py`, `tests/support/roadmap_job_grades.py`, `docs/roadmap/job-success.md`.
- The change applies to the cluster only after the Loki rules and the dashboard sync from git. No dependency change.

## Feasibility

Confirmed with Loki on 2026-12-12: the count of `{namespace="devops", container="main"} |= "roadmap job result:"` over 24 hours is 19 lines in 19 pods, with one line per pod, so the selector counts each line once. Over 7 days the lines in `main` name only the jobs `grade_check`, `docs_audit` and `pages_health`, so no other Argo template (`project-review`, `roadmap-split`, `roadmap-resolve`) prints a result line there today.

## Existing Tool Considered

Loki and LogQL already read the lines, and the issue records that no open tool computes these counts. The change edits one selector. A new tool would cost more tokens and time.
