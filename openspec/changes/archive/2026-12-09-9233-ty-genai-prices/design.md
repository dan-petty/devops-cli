# Design

## Decisions

- One helper, `parse_iso_utc(text)`, replaces the 4 direct calls. A text with no offset counts as UTC, as the ledger and the sandbox write UTC. A text with an offset converts to UTC. The result always has a `tzinfo`, so two results subtract.
- The helper keeps the `ValueError` of `datetime.fromisoformat` for a text that is no timestamp, so the callers keep their `except ValueError` branches.
- The plan reads the URL with `genai_prices.UpdatePrices().url`, the same call as the fetch, so the two cannot differ after a library update. The import is local to the function, as the other price code does.
- The test compares the host with `urlsplit(genai_prices.UpdatePrices().url).hostname`, so it follows the library.

## Rejected alternatives

- A `# ty: ignore[unsupported-operator]` at each site: it hides a real `TypeError` for a mixed pair.
- A pin of ty 1.1.0 or genai-prices 0.2.5: it blocks #9171.
- A copy of the new URL in the plan and the test: it breaks again at the next change of the library.
