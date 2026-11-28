# Design

## Decisions
- Repair `previous_tool` before overwriting `entry`, then write `entry`, then repair `entry.tool_id`. If writing an old-tool neighbour fails, the changed entry in Valkey still holds `previous_tool` and the watermark stops before that issue so recovery retries cleanly.
- Skip entries not yet stored in Valkey (`held is None`) and entries whose stored `near` already equals `checks.related(member).near`. This avoids writing unindexed queued items beyond `limit` and prevents redundant writes when snapshots already agree.
- Track `skip_numbers` (changed entries processed in the batch), `written_neighbours`, and `repaired_tools` across the round so each affected item receives at most one write per round, while `_changed_batch` applies `limit` strictly to changed issues with entries.

## Rejected alternatives
- Rewriting all entries in the snapshot on every sync would multiply store writes when most tools are unchanged.
- Counting neighbour writes against `CONST_ROADMAP_BRAIN_SYNC_MAX_ISSUES` would starve large tool groups.
- Deferring all neighbour writes until after the loop would risk advancing the watermark past a changed item if a failure occurred earlier in a naive per-unit loop.
