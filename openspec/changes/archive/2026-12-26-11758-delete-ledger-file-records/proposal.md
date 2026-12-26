# Proposal

## Why

The ledger of failed rounds is in `valkey-roadmap` (#4565). The older form, the JSON file `service-failures.json` on the volume of the Service, stayed in the code, and only tests used it (#11758):

- `FailureLedger(record=...)` has no production caller, so `keep_state_record` never writes a file.
- The gauge `devops_cli_service_state_unkept` is 0 from the start of the Service, and no later write changes it. So the alert `RoadmapServiceStateUnkept` cannot fire.
- The alert tells a person to check a volume that the Service does not have.
- Four requirements of `roadmap-service-limits` describe the file, and one of them names records for the budget and the halt that do not exist.

## What Changes

- The parameter `record` of `FailureLedger`, its file format, `read_state_record`, `keep_state_record`, `StateRecord` and their two messages are deleted.
- The gauge `devops_cli_service_state_unkept`, the alert `RoadmapServiceStateUnkept`, their promtool cases and the dashboard panel `State: unkept state records in the range` are deleted.
- The tests of the ledger rules use the fake store. The tests of the file format and of the gauge are deleted.
- The specs and the documents describe the entries in `valkey-roadmap`.
- The change folder of #10668 is deleted. Its plan adds a write of the gauge, and #10715 fixed its alert.

## Capabilities

### Modified Capabilities

- `roadmap-service-limits`: the requirements of the ledger name the entry in the store, and the requirement of the gauge is removed.
- `roadmap-service-alerts`: the requirement of the alert is removed, and the list of series of the job `roadmap-service` holds 4 names.
- `metric-instruments`: `SERVICE_SERIES_NAMES` holds 6 names.
- `log-records`: the example of a state file is the file of consecutive failures, which a process with no `valkey-roadmap` writes.

## Impact

- Code: `src/devops_cli/roadmap/run.py`, `src/devops_cli/server/service.py`, the constants, the messages and `src/devops_cli/telemetry/instruments.py`.
- `k8s/devops/`: the alert rules and the dashboard `roadmap-service-telemetry.json`. Two panels take the place of the deleted one.
- A run with no `roadmap.state.url`, such as `devops roadmap run` on a workstation, kept the ledger in memory before, and it does so now.
- A query or a silence outside this repository that names the gauge or the alert finds nothing after the release.

## Feasibility

`git grep` finds `FailureLedger(` one time in `src/`, with no `record`. A write that `valkey-roadmap` does not answer is not silent: `_fails_closed` raises `SharedStateUnavailableError`, the log names the failure ledger, and the sweep ends with status 75.

## Existing Tool Considered

None. The change deletes code and adds none.
