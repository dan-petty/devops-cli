# Proposal: A stage eviction over the storage limit is limit_reached

## Why

Issue #7078. The kubelet evicts a stage pod that fills its own volume over its limit. The stage recovery reads only the pod reason `Evicted`, so it counts this end as a free eviction and makes the item due at once. The new run fills the same volume and is evicted again, up to 3 free times. The implement row reads the pod reason and the pod message and gives such a pod `limit_reached` (#5960). The stage row does not.

## What Changes

- The recover poll gives the pod snapshot of the Job to `recover_stage_checkout`.
- For the end `evicted`, a pod whose reason and message the classifier reads as `limit_reached` gives the failure class `limit_reached`. The end uses no free eviction, and the check-in logs the stage result line.
- Another eviction, such as a node that is low on a resource, stays free up to `CONST_ROADMAP_STAGE_FREE_EVICTIONS`, then gives `ci_infra`.
- `docs/ROADMAP_WORKFLOW.md` names the storage-limit end next to the free evictions.

## Capabilities

- Modified: `roadmap-stage/job` (requirement "An evicted stage Job is free 3 times on one body").

## Impact

A stage item that fills its volume waits for the wait of its class `limit_reached` and counts as a failure of the attempt, instead of three more runs of the same Job. The change reads the snapshot that the poll already holds, so it makes no new request to the cluster. It fits one pull request.

## Feasibility

On main at 4612103a0, `recover_stage_checkout` receives the class name only (`checkout.py`, `_free_stale_unit`), and `_failure_of` gives an `EVICTED` end no class for the first 3 evictions. `PodEnd` holds `reason` and `message`, and `classify_failure` returns `limit_reached` for an `Evicted` pod whose message names the limit of its own volume.

## Existing Tool Considered

Reuse `classify_failure` and `PodEnd`. No outside tool reads a pod reason and a pod message and returns the failure class of the project (alternatives check of the issue). The change adds one small function and no parser.
