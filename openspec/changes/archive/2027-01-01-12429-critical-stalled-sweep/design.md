# Design

## Decisions

- **The severity changes, and not the incident step.** `_warning_alert_signal` in `src/devops_cli/roadmap/incident.py` gives each warning a ticket with no assignee, which is correct for a fault that the jobs can work on. A stalled sweep stops the jobs, so it is not such a fault.
- **The rule stays on the success time.** One alert covers each cause that stops the sweeps: a missing sentinel, a store that does not answer, a halt and a CronWorkflow that does not start. A maintenance pause does not fire it, because a sweep then still runs its rows (#11130).
- **The waiting time stays 25 minutes.** The first sweep after a deployment can need that long (#11120).

## Rejected alternatives

- **A new series and alert for the sentinel.** #11126 removed them, because no long-lived process reads the sentinel now: each sweep pod reads it and ends. A series of a pod that ended goes stale after 5 minutes.
- **A second, critical alert for a stall of all repositories.** It gives two alerts and two issues for one fault, and a stall of the repository that has the incident issues would stay a warning.
- **An assignee on each warning ticket.** 13 of the 16 alerts of the group `roadmap-service` are warnings, and the jobs work on their tickets. A person would get each one.
