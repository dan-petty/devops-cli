# Design

## Decisions
Change the text of `stage_job_ended` only. The value stays `run.windows.spent()`.

## Rejected alternatives
Count the requests of the pod: it needs a new counter for a log line. The window of the installation is the number that matters for the budget.
