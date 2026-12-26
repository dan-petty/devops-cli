# Proposal

## Why

The rows of the roadmap left the Service, and they run in the Workflows `roadmap-sweep` and `roadmap-metrics` (#10978, #10994). The Service is a router with 2 replicas and no Lease. Many texts and parts of the old design stayed (#11135):

- A person or an agent can follow a step that cannot work, such as a read of the Lease `roadmap-service-rows`.
- A review compares the code with the specs, so it can ask for removed code.
- A person can change `service.lanes` and get no effect and no error.
- The start gate of ADR 0068 cannot hold, because a pod with no Lease reports ready at once. So its alert waits for a condition that cannot occur.

## What Changes

- **BREAKING**: the settings `service.lanes` and `roadmap.metrics.interval_minutes` are removed. A configuration that still holds one of them loads, and the key has no effect.
  - `service.lanes` grouped the rows of the Service, and it had no effect since the rows left the Service. ConfigMap `roadmap-limits` sets how many Workflows of one kind run at one time.
  - `roadmap.metrics.interval_minutes` set the interval of the metrics row in `devops roadmap run`. The interval is now always 13 minutes, the old default. In the cluster the setting had no effect, because the schedule of CronWorkflow `roadmap-metrics` decides.
- The Lease, the start gate, the drain of the workers, the cut of the request windows, the idle check, the poll cache and the tick helpers of the sweep are deleted with their tests.
- The label `lane` of the row seconds and the step seconds, the key `lane` of a log line, the span attribute `service.lane` and the step `idle_check` are deleted, because no run gives a lane.
- The alert `RoadmapServiceStartGateHeld` and its promtool test are deleted. The start gate was the only decision of ADR 0068, so its status is `deprecated`.
- The orphan check in `devops roadmap sweep` is deleted. It made no write, and the row `stage` applies the rule.
- `replace_namespaced_custom_object` of the Kubernetes seam and the fields `first_at` and `last_at` of `TriggerBatch` are deleted, because nothing reads them now.
- The change folder of #10593 is deleted. Its plan shares one poll time between the lanes, no task of it was done, and its issue is closed.
- The specs and the documents describe the router and the Workflows.

## Capabilities

### Modified Capabilities

- `roadmap-service-loops` and `roadmap-service-lanes`: removed. `roadmap-sweep`, `roadmap-due-table-naming` and `roadmap-scoped-updates` take the requirements that are still true.
- `roadmap-service-limits`, `roadmap-service-deployment`, `roadmap-state/store`, `roadmap-service-alerts`, `roadmap-row-cadence`, `roadmap-intake-listing`, `roadmap-intake-pods`, `roadmap-implement-job/runner-job` and `roadmap-split`: no requirement names a lane, the Lease, the poll loop or the start gate.
- `github-api-metrics`, `metric-instruments`, `roadmap-service-spans` and `test-workspace-tripwire`: the labels, the steps and the texts with no lane and no start gate.

## Impact

- Code: `src/devops_cli/server/service.py`, `src/devops_cli/roadmap/` (`run.py`, `sweep.py`, `shared_state.py`, `step_metrics.py`), `src/devops_cli/commands/`, the settings and the texts. `src/devops_cli/k8s/lease.py` is deleted.
- `k8s/devops/`: the ConfigMaps, the alert rules and comments. The schedules do not change.
- With `roadmap.metrics.interval_minutes: 60`, `devops roadmap run` ran the metrics row each 60 minutes. Now it runs the row each 13 minutes, and no setting changes this time.
- Kept on purpose: `RoundPause`, `service_poll_context`, and `TriggerBatch` with its subjects.

## Feasibility

No production code calls the deleted code: `git grep` finds each deleted name only in its own module and in its tests. The settings models of `service` and `roadmap` have `extra="ignore"`, so an old key stops no pod. The render of ConfigMap `devops-cli-config` refuses an unknown key of the template, and the template holds none of the two keys now.

## Existing Tool Considered

None. The change deletes code and adds none.
