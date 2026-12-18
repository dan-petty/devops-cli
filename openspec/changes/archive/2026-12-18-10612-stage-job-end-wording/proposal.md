# Proposal: #10612

## Why
The end line of a stage Job said "The pod sent N GitHub requests", but N is the hourly window of the whole installation. A reader took 3558 of 4000 as the spend of one Job (#10607).

## What Changes
The message `stage_job_ended` names the installation and the last hour. The data and the exit code stay the same. This is a message change, so it carries a spec delta.

## Capabilities
Modified: roadmap-stage/job.

## Impact
Readers of the stage Job log only. No setting, metric or exit code changes. No generated documentation holds the old text.

## Feasibility
`RequestWindows.spent()` in `src/devops_cli/roadmap/shared_state.py` reads the window of all requests of the installation. `_end_stage_job` prints it. Confirmed in source.

## Existing Tool Considered
None applies: a one-line text change.
