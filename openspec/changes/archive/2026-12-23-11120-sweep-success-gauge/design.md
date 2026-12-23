# Design

## Decisions
- `run_sweep_for_repo` sends the gauge with `emit`. The tracer exports it at its interval, at the end of the process and at SIGTERM. A deadline in a later repository thus loses no value of an earlier one.
- The alert starts from the repositories that have a trigger series, and removes those with a success in the last 15 minutes. The Service starts these series at zero for each repository of `service.repos`, with the same lower case name. A repository with no success time thus counts. The rule leaves out `other`, the name of a delivery for each other repository.
- `for: 25m` is the longest wait for the first sweep after a deployment. The old sweep can run for 10 minutes, the next tick comes within 5 minutes, and the new sweep can run for 10 minutes. With `for: 20m`, promtool gives a false alert in this case. In 1 day, `devops_cli_roadmap_conflicted_pulls` of the sweep pods had 128 gaps of more than 15 minutes in all repositories, and 25 of more than 30 minutes. So `for: 0m` gives many short alerts.
- A rolling restart of the Service keeps the alert. The Service had 20 pods in 1 day, and its trigger series had no gap at a step of 1 minute. An outage ends the alert, and `RoadmapServiceUnavailable` covers it.
- The value of the expression is not an age, so the summary gives the smallest age at which the alert fires.
- The pause gauge holds the time of the last stop, not the end of the pause. An early `devops roadmap resume` then ends the silence 15 minutes after the last stop.

## Rejected alternatives
- **Compare the age of the last success, with a longer lookback.** Rejected: the alert ends when the lookback does, and a repository with no success gives nothing.
- **Scrape the sweep pods.** Rejected: a pod can end between two scrapes, and the last value is the one that the alert needs.
- **Send the success time during a pause.** Rejected: no sweep ran, so the value would be false.
- **Move the other series that only a row pod writes in this change.** Rejected: `emit` alone does not make them correct, so #11126 holds them.
  - The counters of the job, stage, fix-checks and implement rows start at zero in the Service, and most of their rules select `job="roadmap-service"`. Nothing counts `devops_cli_service_jobs_total` now, because no run gives a lane.
  - The gauges of the suspended rows, of their retry times and of the implement failures in a row go back to 0 from another pod. The rules read the maximum over the pods. With a lookback, the old value would stay. With no lookback, the series ends some minutes after its pod.
  - The metrics pod writes the gauge of the failed webhook deliveries, and its rule selects `job="roadmap-service"`.
