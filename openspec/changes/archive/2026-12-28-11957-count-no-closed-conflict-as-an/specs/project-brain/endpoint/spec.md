# Spec Delta

## ADDED Requirements

### Requirement: The conflict gauge counts only active pairs
`devops_cli_brain_conflicts_open` SHALL count an active entry of a kind only when `conflict_with` names at least one active entry of the same scope. The gauge SHALL emit value 0 for each entry kind seen in the cycle when no active conflict pair remains for that kind.

#### Scenario: Active conflict pair
- **WHEN** An offline test in `tests/roadmap/test_brain_state_metrics.py` puts two active entries with reciprocal `conflict_with` labels in the fake store and reads the gauge from one cycle.
- **THEN** The `devops_cli_brain_conflicts_open` sample for their kind has value 2.

#### Scenario: Each end operation clears the gauge
- **WHEN** An offline test starts with the active conflict pair and applies each of `stale`, `retire`, `supersede` and tombstone to one entry in the fake store, then reads one cycle.
- **THEN** For each operation, the `devops_cli_brain_conflicts_open` sample for the kind has value 0.

#### Scenario: Restore reopens the count
- **WHEN** An offline test ends one entry of the pair, restores it in the fake store, and reads one cycle.
- **THEN** The `devops_cli_brain_conflicts_open` sample for the kind has value 2 and both records keep their `conflict_with` labels.

#### Scenario: Mixed active and ended peers
- **WHEN** An offline test gives one active entry a `conflict_with` list with one active peer and one ended peer and reads one cycle.
- **THEN** The `devops_cli_brain_conflicts_open` sample for the kind has value 1.

#### Scenario: A kind with no conflict emits zero
- **WHEN** An offline test puts one active entry of a kind with no `conflict_with` in the fake store and reads one cycle.
- **THEN** The `devops_cli_brain_conflicts_open` sample for that kind has value 0.
