# Write the Job name of a pod attempt in unit

## Why

Closes #6260. #5500 asked for the field `unit` on each `roadmap job result:` line, the unit name when a pod ran the attempt. `log_job_result` has the keyword (#7592), but no caller gives it, so each line writes `unit=-`, also for an attempt that a Job pod ran. The jobs that run in a Job pod have the Job name, or their caller has it.

## What Changes

- The implement report gives the Job name `name` as `unit`.
- The fix-checks and fix-conflict report gives `ClusterJob.name` as `unit`.
- The stage Job gives its Job name as `unit` on each line: the lines of `finish_stage_job` (through `log_stage_attempts` and `_log_attempts`), the line of `check_in`, the deadline end and the error end. The Service writes the line of a Job that left none through the same functions, so it holds the Job name too.
- A job that runs only in the Service process keeps `unit=-`.
- The capability `roadmap-service-logs` gains the requirement.

## Capabilities

- `roadmap-service-logs`: the Job name in `unit`.

## Impact

The job grade and Loki queries can group the lines of one Job. A line of refine, intake, alternatives and the other Service-only jobs does not change. A stage Job that a person starts with no `roadmap.stage.job` setting keeps `unit=-`.

## Feasibility

On `origin/main` none of the `log_job_result(` calls under `src/devops_cli` gave `unit=`, and the Service log held `unit=-` on each line. `ClusterJob.name`, `name` of `_report` and `job` of the stage functions hold the Job name, as the issue lists with their lines.

## Existing Tool Considered

No open tool covers it: the Kubernetes labels and the resource attribute `k8s.job.name` name the pod of the process that writes the line, and the Service writes the implement and fix lines in its own pod. The change uses the existing `unit` keyword and builds about 20 lines: 30k tokens and 1 hour.
