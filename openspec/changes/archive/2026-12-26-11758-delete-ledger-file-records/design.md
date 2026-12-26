# Design

## Context

`FailureLedger` has two places for its entries: the hash `roadmap:v1:failures:<owner>/<name>` of `valkey-roadmap`, and the memory of the process when `roadmap.state.url` is not set. The file was a copy of the memory.

## Decisions

### Delete the gauge and the alert

A failed write to the store shows in three places. The log line of the sweep names the failure ledger. The run ends with status 75, and Argo starts it again at most 3 times, then the Workflow fails and `ArgoWorkflowFailed` fires. `ValkeyRoadmapDown` fires when the store itself is down for 5 minutes. The gauge adds nothing to these.

### Keep the memory form

A workstation has no `valkey-roadmap`, and `devops roadmap run` still needs a count in one run.

### Keep the rule of an entry with no retry time

An entry of the store can have no `retry_after`, for example after a person lowers `service.max_failed_rounds`. The code and one requirement hold the rule for it, so the tests write such an entry to the fake store.

### Keep `service-consecutive-failures.json`

The implement lane writes this file when the process has no `valkey-roadmap`. It is no part of the failure ledger.

## Rejected alternatives

- **Write the gauge in the row pods.** A row pod that cannot write to the store ends with status 75. The gauge would count a fault that the Workflow already shows.

## Risks / Trade-offs

- **A dashboard outside this repository can read the gauge.** A search of the homelab repository found no such query. Its `k8s/README.md` names the alert in one table row.
