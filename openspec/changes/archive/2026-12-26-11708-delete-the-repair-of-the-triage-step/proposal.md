# Proposal

## Why

The triage premise step refuses an item that lists a completed dependency or its own number, and then removes the number from the section `### Dependencies`. The removal also rewrites the text below the section. When this section is the last one that a person wrote, the step deletes lines, empty lines and indentation of the job blocks `alternatives` and `refine`. In the 326 newest issues, 11 have a number in this section, and the removal of one of these numbers changes a job block in 3 of them (#10943, #11520, #11673).

The repair has no use. Refine, the stage job and the implement job read the same section, and there they wait only for an open issue that is not the item (`dependencies.open_dependency`). So a completed dependency in the section holds nothing back, and it makes no premise false. An item with two completed dependencies stayed refused, because the repair removed one of them (#10270).

## What Changes

- The rules `closed_dependency_completed` and `self_dependency`, the repair and the mark `premise.repaired` are deleted. The step changes no text of an item.
- The step reads the dependencies with `body_dependencies`, the reader of the other jobs. It also finds the heading `## Dependencies`, and it does not take a related issue as a dependency.
- A dependency that is closed as not planned refuses the item, as before.

## Capabilities

### Modified Capabilities

- `roadmap-triage-premise`: of the dependencies only an unplanned one refuses an item, and the step changes no text.

## Impact

- Code: `src/devops_cli/roadmap/steps/premise.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/config/settings.py` and `src/devops_cli/lang/en/help.py`.
- The JSON line of `devops roadmap step premise` has no field `repaired`.
- Documents: the generated reference documents.

## Existing Tool Considered

`body_dependencies` (`src/devops_cli/roadmap/refine/refine.py`) exists and parses the section as CommonMark, so the change deletes the regular expression that did this.
