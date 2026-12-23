# Design

## Decisions
- `run_sweep_for_repo` sends the gauge with `emit`. The tracer exports it at its interval, at the end of the process and at SIGTERM, so a deadline in a later repository loses no value of an earlier one.
- The alert keeps a repository only when the Service has a trigger series for it. The Service starts these series at zero for each repository of `service.repos`, with the same lower case name.
- The pause gauge holds the time of the last stop, not the end of the pause. An early `devops roadmap resume` then ends the silence 15 minutes after the last stop.

## Rejected alternatives
- **Scrape the sweep pods.** Rejected: a pod can end between two scrapes, and the last value is the one that the alert needs.
- **Send the success time during a pause.** Rejected: no sweep ran, so the value would be false.
- **Shorten the lookback of 1 hour.** Rejected: the alert for a sweep that does not run would then end earlier.
- **Move the other series of `SERVICE_SERIES_NAMES` in this change.** Rejected: their counters start at zero in the Service, and their rules select `job="roadmap-service"`, so each needs a change of its rules too.
