# Proposal: #10635

## Why

`list_files` has 16.6 `invalid_args` errors a day and `read_file` about 4.5 in the `refine` row. `refine_investigation.py` answers `error_answer("The commit holds no directory X")`, and `classify_tool_answer_error` maps "holds no " to `invalid_args`. The agent probes a path that may not exist at the commit, for example a path that the plan proposes to create. A missing path is an answer, not a bad argument.

## What Changes

- `list_files` and `read_file` answer `empty_answer` for a directory or file that the commit does not hold, so the metric records `empty`.
- The tool descriptions and the refine judge rules say that a missing path is a normal answer.
- Fits one pull request with #10634, #10635 and #10636, which touch the same files.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-tool-errors`

## Impact

- Changed source: `src/devops_cli/roadmap/refine/refine_investigation.py`, `src/devops_cli/roadmap/refine/refine_judge.py`.
- Tests: tests/roadmap/refine/test_roadmap_refine_investigation.py.

## Feasibility

The tool metrics already read the outcome and class from the answer metadata (`_outcome_of` and `_error_class_of` in `src/devops_cli/roadmap/agent_run.py`), so no new hook is needed.

## Existing Tool Considered

No open tool covers the closed error classes of this project. The change edits existing code and adds no module. Cost: about 20,000 tokens and 1 hour. Internal code deleted: none.
