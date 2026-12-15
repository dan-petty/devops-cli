# Design

## Decisions
- Filter repository-internal spans inside `rule_queries` before `_usable` so dotted config keys, local repo paths, private symbols, and verb-prefixed helper names never consume GitHub code search slots.
- Add `Gate.BOILERPLATE` to `hit_gate` while keeping `Jenkinsfile` and `Makefile` allowed per #6588's plain-text contract.
- Keep `_lines_of` two-pass: prefer non-comment, non-import code lines matching the query, falling back to any matching line when only imports/comments match, or line 1.
- Carry the verified slice as `RelevanceCase.snippet` (up to 512 chars) and honor `Band.REVIEW` / `Band.FLAG` filtering when `brain.reference_relevance` runs in mode `on` while preserving non-filtering `shadow` mode.

## Rejected alternatives
- Dropping all single-word queries: rejected because valid library names (`pydantic_ai`, `httpx2`) are single tokens.
- Enabling `brain.reference_relevance: on` without fitted cuts: rejected per fit-bar spec (`decision-workflows`).
