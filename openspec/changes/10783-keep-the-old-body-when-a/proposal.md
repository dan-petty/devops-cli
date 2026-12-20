# Proposal

## Why

The task job action `update_issue` in `src/devops_cli/roadmap/task_publish.py:131` replaces the whole body of the target issue, so a wrong action from the model destroys the old body text (#10783). This change keeps the old body in the issue and makes the write give the same result on a rerun.

## What Changes

- An `update_issue` action reads the current body of the target issue and writes the masked action text in a marked section at the end of that body, between one start marker and one end marker.
- A rerun replaces the text between the markers in place and adds no second section.
- The old body text and all text outside the markers stay the same.
- The two markers are a job block pair in `src/devops_cli/roadmap/body_hash.py`, so a quoted marker stays a person's text and a write closes an open block before the marked section, as the refine and alternatives blocks do.
- `docs/roadmap/task.md:11` and `src/devops_cli/ai/tasks/roadmap_task.md:15` state the new behavior of `update_issue`.
- The change carries a spec delta: 3 added requirements in `roadmap-task-row`. The publish step is observable behavior of the task job. The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-task-row`: 3 added requirements state that an `update_issue` action keeps the old body, that a rerun replaces the marked section with no second section, and that changed action text replaces only the text between the markers.

## Impact

- Source: `src/devops_cli/roadmap/task_publish.py`, `src/devops_cli/roadmap/body_hash.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/ai/tasks/roadmap_task.md`.
- Tests: `tests/roadmap/test_roadmap_task_publish.py`, `tests/roadmap/test_roadmap_body_hash.py`.
- Documents: `docs/roadmap/task.md`.
- No new dependency, setting, command, option, message string, manifest or egress.
- The change deletes no internal code.

## Feasibility

**Premise verdict:** holds

- The premise is confirmed in source: `src/devops_cli/roadmap/task_publish.py:110-132` handles `update_issue`, and line `131` calls `store.write_issue_body(action.number, redact_text(action.body))` without a read of the old body. The existing test `tests/roadmap/test_roadmap_task_publish.py:143-150` asserts `store.read_issue_body(other) == "New."` for an issue whose body was `"Old."`, so it shows the loss.
- `RoadmapStore.write_issue_body` keeps the job record block only (`src/devops_cli/roadmap/stores/store.py:1816-1818`), so a write of the action body alone drops all other old body text.
- The repository holds the marker block pattern that this change reuses: `_with_block` (`src/devops_cli/roadmap/alternatives.py:1455-1469`) replaces a block between two HTML comment markers or appends one, and `_JOB_BLOCKS` (`src/devops_cli/roadmap/body_hash.py:62-65`) registers job marker pairs so a quoted marker stays a person's text and an open block gets a close before the marker. `job_block_bounds` is at `src/devops_cli/roadmap/body_hash.py:352-357`.
- `docs/roadmap/task.md:11` says "An `update_issue` writes the body of an open issue of the repository", and `src/devops_cli/ai/tasks/roadmap_task.md:15` says `update_issue` holds "the new body of another item". Both lines state the current replace behavior and change with the code.
- Issue #10783 is open in the read-only snapshot of the run. The change fits one pull request.

## Existing Tool Considered

The alternatives check in the body of #10783 records verdict `none`. It found no open, maintained tool that appends a marked section to a GitHub issue body and replaces it on a rerun without a second section. The need is a change to the project's own `update_issue` action, and the project already holds the marker block helpers in `src/devops_cli/roadmap/alternatives.py:1455-1469` and `src/devops_cli/roadmap/body_hash.py`. The change adds no library. Written cost to build and keep: about 8,000 tokens and 1 hour. The change deletes no internal code.
