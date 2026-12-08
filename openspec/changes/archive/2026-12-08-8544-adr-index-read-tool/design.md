# Design

## Decisions

- **Index format**: Reuse `Adr.index_line` (`ADR NNNN: <title>`), which is already the first line of `Adr.entry`, sofull and indexed records share one identifier format.
- **In-force filter in `read_adr`**: Read from the in-force ADRs (`self.adrs` or `read_adrs(self.store)`) and return an error naming the number for any missing or superseded ADR, preventing stale superseded rejections from confirming.
- **Full-check scope**: Keep `read_adrs(store)` intact for `adr_hash_of`, `read_digest`, and `_confirmed_adr` / `_confirmed_adr_conflict`, while `alternatives_request` applies `fit_to_budget(adrs, max_tokens=max_adr_tokens).text`.
- **Headroom guard**: Evaluate `assert_adr_budget_headroom` on the newest ADR in force (`max(adrs, key=lambda item: item.number)`).

## Rejected alternatives

- Keeping only entries that fit in full: drops older ADRs and fails to confirm valid rejections citing them.
- Exposing all files in `docs/adr/` via `read_adr`: risks matching superseded or proposed records.
- Computing `adr_hash_of` only on full entries: misses edits to indexed ADRs in force.
