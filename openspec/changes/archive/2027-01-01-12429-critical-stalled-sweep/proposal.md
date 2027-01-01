# Proposal: #12429

## Why

On 2026-12-11 `valkey-roadmap` ran for more than 18 hours without its sentinel. Each round failed closed (#9468). The critical alert `ValkeyRoadmapSentinelMissing` fired, but no incident issue opened, because the incident step ran in the rounds that had stopped (#9469). The step now runs as its own CronJob and assigns the issue of a critical alert to the commander. The move to the sweep then removed the series of the sentinel and its alert (#11126).

Today the same outage stops each sweep, and only `RoadmapSweepStalled` fires. It is a warning. The incident step opens one ticket for a warning and assigns it to nobody. The jobs that work on a ticket start from the sweeps, so the ticket waits for the jobs that stopped.

## What Changes

- `RoadmapSweepStalled` is critical. The incident step then opens one incident issue for all repositories and assigns the commander.
- A rule test holds the outage: two repositories with no complete sweep for 18 hours.
- A command test holds the first link: a sweep with no sentinel ends with exit 75 and sends no success time.
- `docs/CLUSTER.md` and `k8s/README.md` give the severity and the two checks for an alert that names each repository.

The expression and the waiting time stay. The change fits one pull request and deletes no code.

## Capabilities

- Modified: `roadmap-service-alerts`, two requirements changed and one added.

## Impact

- The assigned issue comes at most about 80 minutes after the last complete sweep: 15 minutes for the success time, 25 for the rule, 30 for the incident step and up to 10 for its schedule.
- The alert is critical also when only one repository stalls, and during a halt. A planned halt needs a silence.
- `devops infra apply` waits for the end of each critical alert, so it also waits for this one.
- An outage of the Service still ends the alert, because its series go away. `RoadmapServiceUnavailable` tells of it and stays a warning.

## Feasibility

The outage was made again offline. The functions `SharedState.round_hold`, `keep_going`, `run_sweep_for_repo` and `_sweep_targets` ran on a store with no sentinel: exit 75, and no success time for two repositories. `promtool` 3.17.0 evaluated the rule for 18 hours: it fires at minute 40 and stays. `evaluate_alertmanager_triggers` and `_publish_incident_signals` read that alert each 10 minutes. With `warning`, one issue opened with no assignee. With `critical`, one issue opened with the commander as its assignee.

## Existing Tool Considered

Prometheus evaluates the rule, `promtool` tests it, and the incident step exists. There is nothing to build.
