# Proposal: #10343

## Why

The guard of the Sloth page alerts has four faults (#10343). One failed event count stops the loop, so later alerts are not judged. `runner-jobs-duration` counts each Job object that still exists, so one slow Job gives an error ratio of 1 while the 28-day count passes 20 events, and one failed event opens a P0 incident. The incident does not say which repository failed. The documents do not give the runs that trigger 1 can never see.

## What Changes

- The step judges each page alert on its own. A query is sent one time in a run, also when it fails.
- A page alert files nothing when the error query of its spec counts fewer than 2 for its series over `burn_rate_hours`.
- The incident names the repository of the series only when GitHub says that it is public. The dry run names that read.
- `docs/guidelines/sre.md` and `docs/CLUSTER.md` give the gap: for a counter SLI, a series whose runs are more than 30 minutes apart opens no incident by trigger 1.

The change fits one pull request.

## Capabilities

- `roadmap-incident`: modified.

## Impact

In mode `on`, a page alert with a `repo` label adds one GitHub read of the repository, which the process keeps for 30 minutes.

The SLI of `runner-jobs-duration` stays wrong until #10339: its counts hold each slow Job object that still exists, so 2 old slow Jobs can open an incident.

## Feasibility

- `evaluate_sloth_page_triggers` of `src/devops_cli/roadmap/incident.py` holds one `try` for the whole loop.
- The `error_query` of `k8s/devops/monitoring/slos/runner-jobs-duration.yaml` reads `last_over_time` with no test of the completion time against the window.
- `gh api repos/<owner>/<name> --jq .private` answers `true` for one repository of `service.repos` of the environment.

## Existing Tool Considered

- Prometheus counts the failed events: the step sends the error query of the spec with the existing `PrometheusClient`.
- `visibility_of` of `src/devops_cli/roadmap/stores/visibility.py` reads and keeps the visibility of a repository.

The change deletes `_read_slo_window_events`.
