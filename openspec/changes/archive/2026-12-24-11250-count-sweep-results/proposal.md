# Proposal: #11250

## Why
The job grades read the result lines from the container logs in Loki. A sweep row that runs in the process of the sweep writes its result line only to OpenTelemetry, so the grade report, the dashboard and `grade-check` miss it (#11250). `devops roadmap brain daily` and the phase `agent` of `devops roadmap resolve` have the same fault. The change of #11212 corrects `devops roadmap step infra-apply`. On 2026-12-24, the report showed 0 attempts for `implement`, `fix_checks`, `fix_conflict`, `retitle` and `brain_daily`, but the OpenTelemetry stream held their lines.

## What Changes
- `devops roadmap sweep`, `devops roadmap brain daily` and the phase `agent` of `devops roadmap resolve` write each result line to stderr, as the other step commands do.
- The two reads of the plan funnel use the container list of the grade report. Their own list did not have the container `main`, so they missed each staged plan of a scheduled run.
- The shared `cli` fixture of the tests fails a pod command that logs a result line and does not write it to stderr one time.

## Capabilities
- `roadmap-service-logs`: a pod command writes each result line to stderr one time.
- `roadmap-job-grades`: the report counts the line of a sweep row one time, and not its OpenTelemetry copy.
- `stage-plan-outcome`: the plan reads use the selector of the grade report.

## Impact
- The grades count the lines of the sweep from the release on. The lines from before stay out, because no container log holds them.
- The refine grade also gets the `gone` lines of the sweep, for refine pods that ended with no result line. Its success share can go down. On the data of 7 days, each job stays above its floor.
- The container logs grow by about 200 result lines, or 61 kB, a day. The other loggers of the wrap wrote no line in the sweep and the brain runs of 24 hours.
- No manifest, query of the dashboard, recording rule or alert changes. The sweep pods run in the container `main`, which each of them reads.

## Feasibility
- In 24 hours, the stream of the sweep in Loki held 161 lines of `retitle`, 8 of `refine`, 4 of `fix_checks`, 3 of `implement` and 2 of `fix_conflict`. The containers of `devops` held none of them.
- In 7 days, `brain_daily` had 36 lines in OpenTelemetry and 0 in a container.
- In 7 days, each other service of the cluster had the same number of lines in OpenTelemetry and in its container. Thus no other command that wrote a line in these 7 days has the fault. `devops roadmap resolve` wrote none, and a test shows the fault in its phase `agent`.
- The text output of the sweep pods is in the container `main` in Loki, so a line on stderr gets there too.
- In 7 days, 85 of 85 staged plans were in the container `main`. The old read of the plan funnel gave 0 staged lines, and the new read gave 85.

The change fits one pull request.

## Existing Tool Considered
Loki, LogQL and `job_lines_to_stderr` of `roadmap/job_result.py` do the work. The change adds no tool and no dependency.
