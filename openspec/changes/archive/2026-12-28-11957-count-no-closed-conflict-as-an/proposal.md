# Proposal

## Why

`devops_cli_brain_conflicts_open` counts every active entry that has a name in `conflict_with`, even after the other entry ended (#11957). A verdict that closes one entry of a conflict leaves the other entry in the gauge, the daily review cannot see a pair with one ended entry, and the `BrainConflictsGrowing` alert asks for a review that cannot clear the series (#11957).

## What Changes

- Count an active entry in `devops_cli_brain_conflicts_open` only when at least one identifier in its `conflict_with` names an active entry of the same scope.
- Emit a zero sample for each entry kind seen in the cycle when no active conflict pair remains for that kind, so a closed conflict clears its series.
- Keep `conflict_with` on `stale`, `retire`, `supersede` and tombstone, so a `restore` of the ended entry reopens the conflict and the gauge counts both entries again.
- State the active-peer rule in the description of `BRAIN_CONFLICTS_OPEN` and in `docs/TELEMETRY.md`.
- Add offline tests for the gauge and the instrument text in `tests/roadmap/test_brain_state_metrics.py` and `tests/telemetry/test_telemetry_instruments.py`.

The gauge is an observable telemetry series of the brain endpoint, so the change carries spec deltas for `project-brain/endpoint` and `metric-instruments`. The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/endpoint`: the conflict gauge counts only active conflict pairs and emits zero for a seen kind when its pair closes.
- `metric-instruments`: the description of `devops_cli_brain_conflicts_open` and the telemetry reference state the active-peer rule.

## Impact

- `src/devops_cli/roadmap/brain_state_metrics.py`: `_entry_samples` indexes active entries per scope, counts active conflict peers, and emits zero samples for seen kinds with no pair.
- `src/devops_cli/telemetry/instruments.py`: description of `BRAIN_CONFLICTS_OPEN`.
- `docs/TELEMETRY.md`: generated row for `devops_cli_brain_conflicts_open`.
- `tests/roadmap/test_brain_state_metrics.py` and `tests/telemetry/test_telemetry_instruments.py`: offline tests.
- No dependency, API or lifecycle change.

## Feasibility

**Premise verdict:** holds

Confirmed against the source at HEAD. `src/devops_cli/roadmap/brain_state_metrics.py:93` counts an entry when `state == "active" and record.get("conflict_with")` and does not read the peer entry. `src/devops_cli/roadmap/brain_state_metrics.py:106` emits a conflict sample only for kinds in the `conflicts` counter, so a closed pair gets no zero sample and the gauge keeps its last value, as the module docstring states at `src/devops_cli/roadmap/brain_state_metrics.py:10`. `src/devops_cli/roadmap/brain_store.py:1586` to `src/devops_cli/roadmap/brain_store.py:1591` keeps every other field on an end op, `src/devops_cli/roadmap/brain_store.py:115` allows a `restore` from `stale`, `retired` and `superseded`, and `src/devops_cli/roadmap/brain_store.py:1590` returns the entry to active with its labels. `docs/TELEMETRY.md:291` holds the old description, `Active brain entries that name another entry in conflict_with (#9693), by kind.` The live mode is plan, and the fix is offline-testable.

## Existing Tool Considered

The alternatives check in #11957 records verdict `none` and finds no tool. The need is a change to the project's own gauge in `_entry_samples`, with about 15 lines of code and no new library. The estimated cost to build, keep and fix it is under 1 hour and about 3,000 tokens. No internal code is deleted.
