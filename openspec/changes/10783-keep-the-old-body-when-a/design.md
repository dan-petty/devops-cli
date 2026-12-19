# Design

## Context

The publish step of the task job handles `update_issue` in `_run_action` (`src/devops_cli/roadmap/task_publish.py:110-132`). Line `131` calls `store.write_issue_body(action.number, redact_text(action.body))`, so the whole old body is lost. `RoadmapStore.write_issue_body` keeps only the job record block (`src/devops_cli/roadmap/stores/store.py:1816-1818`).

The repository already holds the marker block pattern for job sections of an issue body. Refine and alternatives register a start and end marker pair in `_JOB_BLOCKS` (`src/devops_cli/roadmap/body_hash.py:62-65`), and `_with_block` (`src/devops_cli/roadmap/alternatives.py:1455-1469`) replaces an existing block in place or appends one. `body_hash.block_marker_spans` (`src/devops_cli/roadmap/body_hash.py:327-344`) reads only markers that CommonMark parses as HTML blocks of their own, so a marker quoted in a code span or a fence stays person text.

## Goals / Non-Goals

**Goals:**
- Keep the old body text when an `update_issue` action writes to an issue.
- Make an `update_issue` action idempotent: a rerun replaces the marked section and adds no second section.
- Replace only the text between the markers when the action text changes.

**Non-Goals:**
- Save the old body in a comment.
- Change `comment` or `file_issue` actions.
- Change the issue state rule or the action cap.

## Decisions

- **Write the action text in a fixed marked section at the end of the issue body.** Add `CONST_ROADMAP_TASK_UPDATE_START_MARKER = "<!-- devops-roadmap-task-update:start -->"` and `CONST_ROADMAP_TASK_UPDATE_END_MARKER = "<!-- devops-roadmap-task-update:end -->"` in `src/devops_cli/config/constants.py` beside `CONST_ROADMAP_TASK_COMMENT_MARKER` (`:4848`). Add the pair to `_JOB_BLOCKS` in `src/devops_cli/roadmap/body_hash.py:62-65`. In `src/devops_cli/roadmap/task_publish.py`, add `_with_update_section(body, text)` on the pattern of `_with_block` (`src/devops_cli/roadmap/alternatives.py:1455-1469`): call `close_blocks_before_markers`, find the pair with `job_block_bounds`, replace the span in place when the pair exists, else append `close_open_block(body.rstrip())`, a blank line and the block. The block is the start marker, the masked action text on its own line, and the end marker.
- **Read the old body from the target issue record.** `store.issue(action.number)` returns an `IssueRecord` whose `body` holds no job record block (`src/devops_cli/roadmap/stores/store.py:851-855`), and `write_issue_body` keeps the record block (`:1816-1818`). So the old body is kept and the job record is not touched. `_run_action` calls `store.write_issue_body(action.number, _with_update_section(target.body, redact_text(action.body)))`.
- **Use one fixed marker pair per target issue, not a marker keyed by action.** A rerun of any `update_issue` action to the same issue replaces the same section, and the issue holds one marked section. `file_issue` keeps its keyed `_action_marker` (`src/devops_cli/roadmap/task_publish.py:95-96`).

## Rejected alternatives

- **Save the old body in a comment before the write.** Rejected: the issue wants the old text kept in the body, and a comment write adds a second API call through `store.job_comment` (the path that `comment` actions take at `src/devops_cli/roadmap/task_publish.py:114-126`) and needs its own idempotence key. The marked section in the body needs one `store.write_issue_body` call.
- **Match and replace the markers with plain string search.** Rejected: a person can quote a marker in a code span or a fence. `block_marker_spans` (`src/devops_cli/roadmap/body_hash.py:327-344`) and `test_a_marker_in_a_block_that_a_close_ends_stays_a_quote_next_to_an_html_block` (`tests/roadmap/test_roadmap_body_hash.py:319-330`) show that only an HTML block marker bounds a block. Plain search would replace the person's quoted text.
- **Keep the action body as the whole issue body as today.** Rejected: it loses the old body, which is the defect of #10783, and the existing test `tests/roadmap/test_roadmap_task_publish.py:143-150` asserts `store.read_issue_body(other) == "New."` for an issue whose old body was `"Old."`.

## Risks / Trade-offs

- A marker that a person quotes in a code span or a fence must not bound the section → the change uses `body_hash.job_block_bounds` and registers the markers in `_JOB_BLOCKS`.
- A body that leaves a fence or an HTML block open before the marked section can hide the start marker → `close_blocks_before_markers` and `close_open_block` close the open block before the section, as for the refine and alternatives blocks.
- Two actions in one reply that update the same issue write one marked section: the second action replaces the first action text, and the old body stays. The issue asks for one marked section per issue and the same result on a rerun.

## Open Questions

None.
