# Design

## Decisions
- Inspect every `error when evicting pods/"..." -n "..."` line in `drain_check` rather than only the last line of stderr, so an `instance-manager-*` line appearing alongside another blocked pod still fails the check with that blocking pod's detail.
- Keep `Cluster._kubectl` unchanged for all other kubectl operations and run the drain dry-run directly in `drain_check`, reusing `_kubectl_failed` / `MESSAGES.infra.apply_kubectl_failed` error formatting when the check fails.

## Rejected alternatives
- **Cordon the node before running the drain check**: Mutates cluster state before preflight validation and leaves the node cordoned on check failure.
- **Exclude Longhorn pods via `--pod-selector`**: Suppresses real dry-run error lines instead of verifying recorded eviction output.
- **Check only the last line of stderr**: Misses other blocked pods that appear earlier in stderr before an instance-manager timeout line.
