# Design

## Decisions
- Filter server-side on `kubectl get pods` with `--field-selector=status.phase=Running` at every `.items[0]` pod lookup call site (`manifest_plans.py`, `mattermost_bootstrap.py`, `stack_lifecycle.py`).
- Parse `-o json` in `_resolve_mattermost_pod` via pure helper `_first_running_pod(items)` so unit tests can prove ended pods (`Succeeded` / `Failed`) sorted before a `Running` pod are skipped offline.

## Rejected alternatives
- **Filter only on the `Ready` condition client-side**: More parsing complexity without server-side filtering; `--field-selector=status.phase=Running` matches `ai/gateway_tune.py`.
- **Inspect only `mattermost_bootstrap.py` and `manifest_plans.py`**: Left `stack_lifecycle.py` (open-webui) unfiltered; fixing all `.items[0]` pod lookups satisfies the source-scan guarantee.
