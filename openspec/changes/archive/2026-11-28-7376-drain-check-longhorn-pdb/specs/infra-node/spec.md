# infra-node Spec Delta

## ADDED Requirements

### Requirement: Drain check ignores Longhorn instance-manager PDB blocks only
`Cluster.drain_check` SHALL inspect every `error when evicting pods/"<pod>" -n "<namespace>"` line of `kubectl drain --dry-run=server` failure output, returning `None` so node operations and apply proceed only when at least one eviction line is present and every blocked pod is `instance-manager-*` in namespace `longhorn-system`; any other blocked pod or non-eviction error MUST return a failure problem.

#### Scenario: Longhorn instance-manager only
- **WHEN** `kubectl drain --dry-run=server` fails with eviction errors mentioning only `instance-manager-*` in `longhorn-system`
- **THEN** `Cluster.drain_check` returns `None` and `node drain` / `apply` proceed to drain

#### Scenario: Longhorn instance-manager paired with another blocked pod
- **WHEN** `kubectl drain --dry-run=server` reports both `instance-manager-*` in `longhorn-system` and another blocked pod
- **THEN** `Cluster.drain_check` returns a failure problem naming the non-Longhorn blocked pod
