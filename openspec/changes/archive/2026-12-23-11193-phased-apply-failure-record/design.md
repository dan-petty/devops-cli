# Design

## Decisions
1. **Pass an `on_failure` callback into `apply_saved_plan`.** Keeps the existing `record=True` exception contract intact for all callers while giving `collect_infra_apply` the exact `ApplyReport` (including `result`, `reason`, `changed`, `retries`, and `hosts`) built inside `apply_saved_plan`.
2. **Return from `collect_infra_apply` on a captured failure report.** In `k8s/devops/runner-sizes/base/cronjob-runner.yaml`, `agent` is an `initContainer` and `publish` is the main container. Exiting non-zero in `agent` skips `publish`. Returning matches the existing failed-plan path so `publish` records the failure and exits `1`.

## Rejected alternatives
- **Write `out/infra-apply.json` and re-raise in `agent`.** Rejected because Kubernetes does not run `publish` after an `initContainer` exits non-zero.
- **Construct a separate `ApplyReport` in `collect_infra_apply`.** Rejected because `progress.changing`, `progress.changed`, and `progress.retries` live inside `apply_saved_plan`.
