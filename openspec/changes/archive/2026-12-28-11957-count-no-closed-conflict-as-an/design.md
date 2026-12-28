# Design

## Context

See `proposal.md` - Why. `_entry_samples` at `src/devops_cli/roadmap/brain_state_metrics.py:75` loops over each scope from `known_scopes()` at `src/devops_cli/roadmap/brain_state_metrics.py:79`. It counts an active entry at `src/devops_cli/roadmap/brain_state_metrics.py:93` when `conflict_with` is truthy, without reading the peer entry, and emits conflict samples only for the keys of the `conflicts` counter at `src/devops_cli/roadmap/brain_state_metrics.py:106`. The module docstring at `src/devops_cli/roadmap/brain_state_metrics.py:10` states that a cycle which sends nothing keeps the last value of each gauge, and `publish_state` at `src/devops_cli/roadmap/brain_state_metrics.py:204` sends only the samples that `collect_state` returns.

On the lifecycle side, `_END_STATES` at `src/devops_cli/roadmap/brain_store.py:97` maps `stale`, `retire` and `supersede`, and `_ended_or_active` at `src/devops_cli/roadmap/brain_store.py:1586` keeps each other field, including `conflict_with`, when it ends an entry. `_FROM_STATES` at `src/devops_cli/roadmap/brain_store.py:115` allows `restore` from `stale`, `retired` and `superseded`, and `src/devops_cli/roadmap/brain_store.py:1589` sets the state back to active and `src/devops_cli/roadmap/brain_store.py:1591` returns the entry without removing labels. A tombstone ends an entry through the same writer function with the state `retired`.

## Goals / Non-Goals

Goals:

- Count an active entry in `devops_cli_brain_conflicts_open` only when another active entry of the same scope is named in its `conflict_with`.
- Emit a zero sample for each entry kind seen in the cycle, so a closed pair clears its series.
- Keep the existing labels so a restore reopens the pair.
- State the active-peer rule in the instrument description and `docs/TELEMETRY.md`.

Non-Goals:

- Change the `conflict` class of the daily review in `src/devops_cli/roadmap/brain_review.py:395`.
- Change the `BrainConflictsGrowing` alert rule.
- Change the lifecycle or remove `conflict_with`.
- Add a dependency.

## Decisions

### Build the active identifier set for each scope

In `_entry_samples`, after reading `entries_of(scope)`, build a set of identifiers whose `state` is `active` for that scope. Count an active record when at least one identifier in its `conflict_with` is in that set. A named identifier that is missing or in another state does not count. This matches the review rule at `src/devops_cli/roadmap/brain_review.py:395`, which pairs entries within one scope and treats a conflict as open while both entries are active.

### Emit zero for each seen kind

Track every `kind` that appears among the entries read in the cycle, and emit `BRAIN_CONFLICTS_OPEN` with the counter value, which is 0 for a kind with no active pair. A gauge keeps its last value when no sample arrives (`src/devops_cli/roadmap/brain_state_metrics.py:10`), so a closed conflict needs a zero sample to clear the series. This keeps the series set bounded by the kinds that the store holds.

### Keep `conflict_with` unchanged

The gauge reads the lifecycle states and does not edit the stored labels. `_ended_or_active` already keeps `conflict_with` on an end (`src/devops_cli/roadmap/brain_store.py:1586`), and a `restore` sets the state back to active without removing labels (`src/devops_cli/roadmap/brain_store.py:1589` to `src/devops_cli/roadmap/brain_store.py:1591`), so both entries count again with no write from the metrics cycle.

### State the rule in the instrument and telemetry reference

The description of `BRAIN_CONFLICTS_OPEN` at `src/devops_cli/telemetry/instruments.py:1050` SHALL state that the gauge counts active brain entries with at least one active entry in `conflict_with`, by kind. `docs/TELEMETRY.md` is generated from `INSTRUMENTS` by `devops docs generate` (`src/devops_cli/docs/generator.py:124`), and the hook `docs-check` checks the match.

## Rejected alternatives

- **Send no sample when the count is zero.** The gauge keeps its last value of 1 (`src/devops_cli/roadmap/brain_state_metrics.py:10`), which is the defect that #11957 reports. A zero sample clears the series.
- **Remove `conflict_with` when an entry ends.** A `restore` must reopen the conflict, and `_ended_or_active` keeps the labels for that reason (`src/devops_cli/roadmap/brain_store.py:1586` to `src/devops_cli/roadmap/brain_store.py:1591`). Editing the label in the review or lifecycle also adds a write to the review verdict.
- **Emit a zero sample for every kind in `KINDS`.** `KINDS` at `src/devops_cli/roadmap/brain_store.py:82` has 5 kinds, so the gauge would always hold 5 series, including kinds with no entry or no conflict. Emitting zeros for the kinds seen in the cycle clears closed pairs without adding series for absent kinds.

## Risks / Trade-offs

- A kind whose last entry is deleted from the store, rather than ended, is no longer seen in the cycle and gets no zero sample. The lifecycle end operations in #11957 keep the entry in the store, so they are covered; a deleted kind keeps its last sample until an entry of that kind appears again.
- A conflict label that names an entry in another scope no longer counts. The review pairs entries within one scope (`src/devops_cli/roadmap/brain_review.py:395`), so such a label is no open conflict.

## Migration Plan

No migration. The next 60 s cycle of the brain endpoint emits the corrected count and a zero sample for each seen kind with no pair.

## Open Questions

None.
