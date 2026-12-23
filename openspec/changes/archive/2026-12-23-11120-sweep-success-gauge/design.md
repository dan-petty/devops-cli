# Design

## Decisions
- `run_sweep_for_repo` sends the gauge with `emit`. The tracer exports it at its interval, at the end of the process and at SIGTERM, so a deadline in a later repository loses no value of an earlier one.
- The alert keeps a repository only when the Service has a trigger series for it. The Service starts these series at zero for each repository of `service.repos`, with the same lower case name.
- The pause gauge holds the time of the last stop, not the end of the pause. An early `devops roadmap resume` then ends the silence 15 minutes after the last stop.
- The alert reads the success gauge of the past day, not of the past hour. No pod sends a success during a stall, so with 1 hour the alert ended while the stall went on. The join with the trigger series drops a repository that left `service.repos`, so the longer lookback adds no false alert for it.

## Rejected alternatives
- **Scrape the sweep pods.** Rejected: a pod can end between two scrapes, and the last value is the one that the alert needs.
- **Send the success time during a pause.** Rejected: no sweep ran, so the value would be false.
- **Move the other series that only a row pod writes in this change.** Rejected: `emit` alone does not make them correct, so #11126 holds them.
  - The counters of the job, stage, fix-checks and implement rows start at zero in the Service, and most of their rules select `job="roadmap-service"`. Nothing counts `devops_cli_service_jobs_total` now, because no run gives a lane.
  - The gauges of the suspended rows, of their retry times and of the implement failures in a row go back to 0 from another pod. The rules read the maximum over the pods, so the old value would stay in a lookback, and with no lookback the series ends some minutes after its pod.
  - The metrics pod writes the gauge of the failed webhook deliveries, and its rule selects `job="roadmap-service"`.
