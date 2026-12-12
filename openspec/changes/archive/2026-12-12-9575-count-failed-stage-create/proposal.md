# Proposal: #9575

## Why

When the Kubernetes API refuses the create of a stage Job, the attempt writes no job result line, so the job grade for `stage` counts too few failed attempts (#9575). On 2026-12-12 between 02:06 and 02:25 the Service logged 6 ERROR lines for a refused create (HTTP 403 by the admission policy `roadmap-service-jobs`, for the items #1299, #1325 and #9456). The grade of `stage` still showed 10 of 11 attempts, although about 6 more attempts failed. In `src/devops_cli/roadmap/stage/stage_submit.py`, `_submit` catches `ClusterJobError`, releases the check-out and raises the error again. The row loop in `run.py` only counts the failure, and `service.py` logs the ERROR line. No `log_job_result` call runs on this path. No Job exists, so no check-in can write the line.

## What Changes

- `_submit` of `stage_submit.py` calls `log_job_result(RoadmapJob.STAGE, repo, item, "failed", failure=FailureClass.REFUSED_TOOL, effort=..., unit=<job name>)` before it raises the error again. The class `refused_tool` is no member of `INFRA_CLASSES`, so the line counts in the ratio: a policy refusal is a fault of the configuration, and only a person or an agent can fix it.
- `docs/roadmap/job-success.md` says that the row `stage` writes this line, and `docs/ROADMAP_WORKFLOW.md` adds the case to the class `refused_tool`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/job`: a new requirement holds the line of a refused create.

## Impact

- `src/devops_cli/roadmap/stage/stage_submit.py`, `tests/roadmap/stage/test_roadmap_stage_submit.py`.
- `docs/roadmap/job-success.md`, `docs/ROADMAP_WORKFLOW.md`.
- No dependency, no manifest and no setting change. The change shares one pull request with #9542, which edits the same page of the documentation.

## Feasibility

Confirmed in this checkout on 2026-12-12: `_submit` has no `log_job_result` call between `service_release` and `raise`, and the test `test_a_failed_create_releases_the_check_out_and_the_claim` shows that the error leaves the round. The new test fails before the change with an empty list of result lines and passes after it.

## Existing Tool Considered

None. The line comes from `log_job_result`, the one writer of result lines in the project. A new tool would cost more tokens and time than the one call.
