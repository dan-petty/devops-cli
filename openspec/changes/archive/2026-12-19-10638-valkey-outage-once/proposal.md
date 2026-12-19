# Proposal: #10638

## Why
When `valkey-roadmap` refuses connections, each row of each lane counts `result="error"` in the jobs counter, and each lane counts one round failure. One outage gave 28 error counts in one minute. A shared-state outage is not a defect of a row, and the code is meant to fail closed.

## What Changes
A job that ends with `SharedStateUnavailableError` counts `result="held"` and not `error`, in the jobs counter and in the row seconds. A round of the worker that ends with it has the result `held` and counts no round failure. The pause logic does not change.

## Capabilities
Modified: `service-job-results`.

## Impact
The job failure alert and the error rate read real failures only. The jobs counter and the row seconds gain the result `held`.

## Feasibility
`failed_result` in `src/devops_cli/roadmap/work_span.py` maps the error to `held`. The worker in `src/devops_cli/server/service.py` sets the round result. Test: `tests/roadmap/test_roadmap_run_job_counts.py`.

## Existing Tool Considered
The result `stopped` of #2753 already covers the same split. The change adds one constant and no new mechanism.
