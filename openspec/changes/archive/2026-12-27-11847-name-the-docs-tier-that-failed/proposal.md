# Proposal: #11847

## Why

`devops brain search` names no docs tier in `unavailable` when that tier fails. The brain endpoint has no embedding key at this time, so the gateway answers 401 to each embedding. The answer of the endpoint has no key `unavailable`, and the endpoint counts the call as `ok`. A reader sees an incomplete answer as a complete one, and the alert `BrainSearchDegraded` cannot fire for this cause.

## What Changes

- The search names `docs` in `unavailable` when the docs tier failed. The endpoint then counts the call as `degraded`.
- A docs tier that is off (`ai.rag.enabled` is false, or no `qdrant.url`) is no failure, and the search does not name it.
- One warning names the cause: the type of the error and the HTTP status. It holds no text of the query.
- The plain output of the command prints one line with the tiers that failed.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/service`: the states of the docs tier, and the plain output of a search.
- `project-brain/endpoint`: the outcome of a search.

## Impact

- The checkout hits come as before: for a docs tier that failed and for one that is off.
- The only readers of the search are the command `devops brain search` and the MCP tool `brain_search`, which runs the command. The alternatives check (#4682) reads the brain index and not the search. No row and no job of the Service calls the search.
- The SLO `brain-mcp-availability` counts `degraded` as a good event, so it does not change. The alert `BrainSearchDegraded` can fire from 20 searches in one hour while the endpoint has no embedding key. This is the purpose of the alert.
- A run of the command with such a warning has the severity `warning` in `devops_cli_command_total`, and still exits 0.

## Feasibility

Read on 2026-12-27 on 10dab0970. `search_brain` uses the state of the docs tier for the checkout hits only. The list `unavailable` comes from the tiers that are late and from the entries tier. A test with an embedding server that answers 401, a Qdrant that answers 403, a Qdrant that is down and a store with no collection gives no key `unavailable` in each case.

## Existing Tool Considered

None: `unavailable`, the outcome `degraded` and the alert exist (#8888, #9693). The change fills them. Cost: about 90,000 tokens and 1 hour.
