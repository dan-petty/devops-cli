# roadmap-alternatives Specification

## Purpose

Keep phased alternatives state handoff compact and bounded across `prepare`, `agent`, and `publish`.

## Requirements

### Requirement: Compact serialized inventory in phased alternatives state
`SerializedInventory.from_inventory` SHALL store extracted installed package names and deployed repository slugs rather than raw deployed file text so `state/state.json` stays under `CONST_ROADMAP_PHASE_JSON_MAX_BYTES` when deployed paths exceed 1 MiB.

#### Scenario: Large deployed tree stays under state size limit
- **WHEN** `prepare_alternatives` runs on a clone whose `k8s/` directory exceeds 1 MiB alongside a deployed container image reference and an `apt-get install` line
- **THEN** `state/state.json` is smaller than `CONST_ROADMAP_PHASE_JSON_MAX_BYTES` and `publish_alternatives` succeeds while still classifying the deployed tool as `in-use`
