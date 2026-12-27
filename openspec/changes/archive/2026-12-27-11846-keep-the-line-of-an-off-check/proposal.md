# Proposal

## Why

The row `RoadmapServiceAlternativesNotSearching` of the alert table in `docs/CLUSTER.md` tells the reader to find `The alternatives check of <repo> is off` in the log of the Service. No log holds this line (#11846):

- The row `alternatives` runs in `devops roadmap sweep` now, not in the Service process.
- In a sweep, an `INFO` line of a module logger goes to no handler. Only the loggers of `_LINE_LOGGERS` (`src/devops_cli/roadmap/job_result.py`) write `INFO` lines to stderr, and only the logger of the result lines exports them.
- Loki has no such line from the sweep in the 14 days before 2026-12-27.

Two more lines that `docs/CLUSTER.md` names have the same defect: the branch that the row `open` names in the mode `plan`, and the implement Job that left its item out.

## What Changes

- These three lines use `log_job_line`. The pod log and the exported records then hold them, with the repository.
- The alert table gives the Loki query of the line that says why the check is off. It also sets the variable `Job` of the dashboard to `All`: with `roadmap-service`, the panels of the check are empty.
- The log level of the other loggers does not change.

## Capabilities

### Modified Capabilities

- `roadmap-service-logs`: a new requirement for the lines that a document names.

## Impact

- Code: `alternatives_submit.py`, `open_row.py`, `implement/implement_submit.py`, and one message text.
- Log volume: 6 lines a day for each repository with the check off (`design.md`, Volume).
- `devops roadmap alternatives --confirm`, outside a job, prints the line on the terminal.

## Feasibility

`log_job_line` writes on the logger `devops_cli.roadmap.job_result`. The OpenTelemetry handler exports its `INFO` records, and `devops roadmap sweep` runs each target in `job_lines_to_stderr()` and in the scope of its repository.

## Existing Tool Considered

`log_job_line` is the present helper for a line that a person must find in the log of a job. The change adds no logger, no handler and no state.
