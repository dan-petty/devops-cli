# Design

## Decisions

1. **Derive pod termination wait from workload grace period**:
   `_read_workload` reads `spec.template.spec.terminationGracePeriodSeconds` (defaulting to `DEFAULT_K8S_VOLUME_MOVE_POD_GRACE_SECONDS = 30`). `_stop_wait_seconds()` computes `max(DEFAULT_K8S_VOLUME_MOVE_WAIT_SECONDS, max_grace + DEFAULT_K8S_VOLUME_MOVE_GRACE_BUFFER_SECONDS)` (`30s` buffer) and applies `timeout=_wait_timeout(wait_seconds)`.
2. **Explicit opt-in `--allow-baseline` window after Argo CD settles**:
   `plan_volume_move(..., allow_baseline=False)` sets `baseline_window = allow_baseline and _enforces_restricted(...)` and `non_root = enforces_restricted and not baseline_window`. During `pause()`, after pausing Argo CD Applications and running `_settle()`, if `baseline_window` is `True`, `_MoveRun` pushes a LIFO undo hook to restore `pod-security.kubernetes.io/enforce=restricted` before applying `enforce=baseline`. On success, `resume()` restores `restricted` before unpausing Argo CD.

## Rejected alternatives

- **Increase `DEFAULT_K8S_VOLUME_MOVE_WAIT_SECONDS` from `300` to `690` globally**:
  Rejected in `src/devops_cli/config/defaults.py`, because a static constant still times out on any workload with `terminationGracePeriodSeconds` greater than `660` (`690 - 30`), while inflating unrelated waits (`pvc` bind and pod cleanup) from `300s` to `690s`.
- **Automatically lower Pod Security `enforce=restricted` to `baseline` without `--allow-baseline`**:
  Rejected in `plan_volume_move` (`src/devops_cli/k8s/volume_move.py`), because relaxing namespace admission enforcement during a move expands pod privileges and requires explicit operator opt-in.
