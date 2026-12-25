# Proposal: #11564

## Why

`devops roadmap brain restore-entries` deletes the field `_canary` of the live hash `roadmap:v1:brain-entries` and counts it as a deleted entry (#11564). The reader of the snapshot leaves out each field that starts `_`, but the list of the live entries to delete does not. Until the next repair run writes the canary again, a backup of the store holds none, and the restore test of that backup fails.

## What Changes

- A restore keeps each live field whose name starts `_`, and it does not count it.
- An entry that the snapshot does not hold still goes, as before, when the snapshot has a hash for its scope. The spec now names this limit, which the code had already.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `project-brain/durable-entries`: a restore keeps a live field that is no entry.

## Impact

- Source: `src/devops_cli/roadmap/brain_purge.py`.
- Tests: `tests/roadmap/test_brain_restore_entries.py`.
- No setting, command, option, metric, document or manifest changes.

## Feasibility

**Premise verdict:** holds

The new test failed before the fix with 2 deleted entries in place of 1: the restore deleted the canary and the entry.

## Existing Tool Considered

None covers the need: the rule for fields that start `_` belongs to this project. The change is one condition in the present list, about 5k tokens. Internal code deleted: none.
