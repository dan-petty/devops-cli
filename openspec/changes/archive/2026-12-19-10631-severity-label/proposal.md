# Proposal: #10631

## Why
`devops_cli_command_total`, `devops_cli_roadmap_tool_calls_total` and `devops_cli_service_jobs_total` do not tell a designed failure from a crash, and a run that ends with a warning looks like a clean run. A rate of `error` mixes verdicts, refusals, network outages and real defects.

## What Changes
The three counters get the label `severity` with the values `ok`, `warning`, `handled_error` and `unhandled_error`. The values `status`, `outcome` and `result` keep their meaning. A handler counts the records at WARNING of each run, so no call site counts a warning. A tool call has no warning level.

## Capabilities
Modified: `command-telemetry` (severity label).

## Impact
No alert, recording rule or dashboard changes. A query can now split the error rate into designed failures and exceptions. The counter pre-seeding names the label.

## Feasibility
`src/devops_cli/main.py` records the exit of a command in five places and knows each cause. `emit_tool_call` is the one place that counts a tool call. `_count_job` is the one place that counts a service job. Tests: `tests/telemetry/test_run_severity.py`, `tests/roadmap/test_roadmap_run_job_counts.py`, `tests/roadmap/test_roadmap_tool_error_classes.py`.

## Existing Tool Considered
The names of OpenTelemetry semantic conventions (`error.type`, log severity numbers) are in use; they have no four-level label. The change adds one enum and one `logging.Handler` from the standard library.
