# Design: #7388

## Context
`read_digest` filters out missing near items in `_near_items` and drops over-budget entries in `_fitted`. Once `BrainDigest` is returned to `alternatives.py`, callers cannot reconstruct whether any named near item, tool entry or over-budget entry was omitted.

## Goals / Non-Goals
- **Goals**:
  - Classify every brain read inside `read_digest` into `BrainFirstRead.ANSWERED`, `BrainFirstRead.PARTIAL`, or `BrainFirstRead.NONE`.
  - Emit `devops_cli_brain_first_reads_total` once per alternatives check that reads a brain index, with `row="alternatives"` and `result=<value>`.
  - Preserve the existing `brain-sync` emission with `row` only (no `result` attribute).
- **Non-Goals**:
  - Changing the brain index schema or adding new Valkey keys.
  - Modifying `brain-sync` counter semantics.

## Decisions
1. **Enum placement**: Add `BrainFirstRead(StrEnum)` beside `BrainRead` and `BrainWrite` in `src/devops_cli/config/constants.py`.
2. **Classification in `read_digest`**: `_near_items` returns `(items, missing_near)`. `read_digest` checks `missing_tool = any(tool_id not in tools for tool_id in tool_ids)` and `cut = len(entries) < len(built)`. Empty `entries` returns `BrainFirstRead.NONE`; non-empty `entries` returns `PARTIAL` if any of `missing_near`, `missing_tool`, or `cut` holds, else `ANSWERED`.
3. **Emission site**: Emit in `_check_item` (`src/devops_cli/roadmap/alternatives.py`) right after `read_digest` when `brain is not None`, so checks with `roadmap.brain.digest="off"`, no `roadmap.state.url`, or a skip class record no count, while checks against an unavailable store record `result="none"`.

## Risks / Trade-offs
- **Cardinality**: Adds 3 bounded label values (`answered`, `partial`, `none`) under `row="alternatives"`.
- **Series separation**: Queries for the check ratio filter on `result!=""` to exclude the `brain-sync` series that carries only `row`.
