# Proposal: #10634

## Why

In 24 hours `research_grep` has 18 errors and `research_lookup` has 10.5 refusals in the `alternatives` row. The answer "The research index is not available." (`src/devops_cli/roadmap/ask_tools.py`) matches no token of `classify_tool_answer_error`, so it counts as `exit_nonzero`. The tools are offered although the store is missing, because `alternatives.py` and `refine_investigation.py` check `self.research is not None`, and `research_ask` returns an object also when `_try_build_store()` gave none.

## What Changes

- `research_ask` returns `None` when the research store does not exist, so a run offers `research_lookup` and `research_grep` only with a store.
- Add the error class `index_unavailable` to `ToolErrorClass`. `error_answer` takes an optional class, as `refused_answer` does, and the grep answer of an index that went away uses it.
- `RoadmapToolErrorsRise` leaves out the handled classes (see #10636).
- Fits one pull request with #10634, #10635 and #10636, which touch the same files.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-tool-errors`

## Impact

- Changed source: `src/devops_cli/roadmap/agent_run.py`, `src/devops_cli/roadmap/ask_tools.py`, `src/devops_cli/telemetry/instruments.py`, `docs/TELEMETRY.md`.
- Tests: tests/roadmap/test_roadmap_ask_tools.py.

## Feasibility

The tool metrics already read the outcome and class from the answer metadata (`_outcome_of` and `_error_class_of` in `src/devops_cli/roadmap/agent_run.py`), so no new hook is needed.

## Existing Tool Considered

No open tool covers the closed error classes of this project. The change edits existing code and adds no module. Cost: about 20,000 tokens and 1 hour. Internal code deleted: none.
