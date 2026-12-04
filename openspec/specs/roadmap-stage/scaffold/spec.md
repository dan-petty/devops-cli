# roadmap-stage/scaffold Specification

## Purpose
How the stage job keeps the App-only branch of a Ready item when it judges the `stage.pending` mark of that item.

## Requirements

### Requirement: The orphan cleanup keeps an App-only branch of a Ready item
The stage job MUST NOT delete an App-only branch of a Ready item when it judges a `stage.pending` mark, and SHALL keep `stage.pending` set while clearing the other keys in `STAGE_REMOVAL_KEYS`. The cleanup SHALL clear `stage.pending` when it deletes the branch or clears a gone orphan.

#### Scenario: An orphan mark on a Ready item with an App-only branch
- **WHEN** a Ready item holds a `stage.pending` mark older than 1 hour and its branch holds only App commits
- **THEN** the job makes no delete of the branch, keeps `stage.pending`, and sets the other keys of `STAGE_REMOVAL_KEYS` to `None`
