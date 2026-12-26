# Proposal

## Why

The triage premise step refuses valid items. A refused item goes back to New and waits there until somebody changes its text, and no comment says which text is wrong.

- The rule `field_present` refuses an item when one line holds an absence phrase, such as "has no", and the name of any class member that exists. In 330 issues of the project it matched 7 items, and each of them is valid (#11672, #11659, #11227, #11130, #9255, #9212, #9199).
- The one repair removes one completed dependency. An item with two of them stays refused (#10270).
- The comment of the stage job names the rule only.

## What Changes

- The rule `field_present` and its code are deleted. The stage job already probes the same claim with a stricter reader, at the staging commit. It now uses the result also for an item that the triage passed.
- The one repair removes each completed dependency.
- The step records its reason in `premise.reason`, and the comment that returns the item to New holds that reason.

## Capabilities

### Modified Capabilities

- `roadmap-triage-premise`: the step reads no code, one repair removes each completed dependency, and the return names the reason.

## Impact

- Code: `src/devops_cli/roadmap/steps/premise.py`, `src/devops_cli/roadmap/stage/stage_job_phases.py`, `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/stores/store.py` and `src/devops_cli/lang/en/messages.py`.
- Documents: `docs/roadmap/stage.md`.
- An item that the old rule refused keeps its recorded verdict until its text changes.

## Existing Tool Considered

The probe of the stage job (`probe_premise` in `src/devops_cli/roadmap/stage/stage_probe.py`) exists and does this check, so the change deletes the second reader.
