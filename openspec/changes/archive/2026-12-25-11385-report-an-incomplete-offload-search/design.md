# Design

## Decisions

- **A walk reports what it left out.** `_walk_python_files` and `_scout_files` stop at the first file past the limit and return that fact. A tree of exactly the limit is read to its end, so it is a success.
- **One function builds the result of a search.** `SubAgentSlot._search_result` sets the status, the note in `output` and the same note in `error`. The note comes first, because `_bound_text_lines` in `src/devops_cli/ai/mcp/server.py` cuts long output at its end.
- **`ai harness run` follows the same rule.** `_evaluate_tiered_status` gave `failed` for each status other than `success`, so an incomplete search would show as "Search failed".

## Rejected alternatives

- **Remove the limits of the harness searches.** The decision of #11385 keeps the command and the limit.
- **Report the limit when the count of files equals it.** A tree of exactly 100 files is read in full, and an acceptance criterion of #11385 asks for `success`.
