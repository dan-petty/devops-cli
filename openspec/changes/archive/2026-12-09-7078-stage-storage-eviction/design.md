# Design

## Decisions

- `_free_stale_unit` already holds the pod snapshot, so it passes `pods` to `recover_stage_checkout`. The new parameter has the default `()`, so a caller with no snapshot keeps the old rule.
- `_storage_limit_eviction(pods)` gives each pod end to `classify_failure` and takes the class `limit_reached`. The rule of the storage limit stays in one place, the classifier of the implement row (`_OWN_STORAGE_LIMIT`).
- A `limit_reached` end is no free eviction, so `stage.evictions` stays as it was and the check-in writes the failure class and the result line.

## Rejected alternatives

- Delete the Job at the first storage-limit eviction while a replacement pod runs: only an exit 75 inside the 1 s grace period starts a replacement pod, and `backoffLimit: 2` bounds it.
- Change the `podFailurePolicy`: a rule of `onPodConditions` matches only the type and the status of a pod condition, so it cannot tell a storage-limit eviction from a node-pressure eviction.
- A second field `kill`: the class `limit_reached` already says it.
