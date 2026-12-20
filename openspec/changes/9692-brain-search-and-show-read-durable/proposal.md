# Proposal: Brain search and show read durable entries (#9692)

## Why

The owner decided on 2026-12-13 that agents, jobs and local clients share one hosted brain (#9643, ADR 0072). #9691 and #9640 now write durable entries to `valkey-roadmap`. No read path shows them. Facts at HEAD (`main`, 2026-12-20):

- **No entries tier.** `search_brain` reads the digest, the docs, the index and the checkout (`src/devops_cli/roadmap/brain_service.py:607-619`). No source reads a `brain-entries` hash. `brain_store.entries_of` reads one, and no read path calls it.
- **No deadline.** The tiers run one after another. One Qdrant request can wait 300 s (`DEFAULT_QDRANT_TIMEOUT_SECONDS`). A stalled Qdrant holds a search for minutes.
- **`show` reads one id kind.** `read_brain_entry` reads only `item:<n>` (`brain_service.py:622-631`). It cannot show an entry or a proposal.
- **No visibility rule.** The only scope rule is the repository in the key. No function says what a caller of a public repository, a job or a digest may read.
- **No setting limits a tier.** `RoadmapBrainConfig` holds no time limit.
- **Two tools are missing.** The command group has `search`, `show`, `add` and `update`. No `brain list` and no `brain digest` exist, so #9696 and #9697 cannot read the entries of a client.

## What Changes

- Add one visibility function, `allowed_visibility(caller, scope)`, in a new module `src/devops_cli/roadmap/brain_visibility.py`. `search`, `show`, `list` and `digest` call it. The brain server (#9693) and the job digest (#9695) call it when they read entries. The repair step and `brain_digest.py` read only the old index kinds, so they stay as they are.
- Add the entries tier to `search_brain`. It reads `roadmap:v1:brain-rev` with one `HGETALL`, reloads only the scopes whose rev changed (at most once in 30 s for each scope, at once when `purged_at` changes), filters by visibility, `state` and `review_state`, and ranks with `bm25_scores`.
- Run the tiers in parallel under one deadline. Add the settings `roadmap.brain.tier_timeout_seconds` (2 s), `embed_timeout_seconds` (3 s) and `server_budget_seconds` (8 s). Pass the limits to the Qdrant and embedding clients. A settings check refuses a tier limit that is not below the server budget. A tier that fails or stalls is `unavailable` and does not fail the call.
- Give each hit the hit form of decision 4 of `design.md`. Mark a decision entry as a claim. Render each body as a JSON string in a data block with its origin.
- Make `devops brain show` take `item:<n>`, `entry:<id>` and `proposal:<id>`, with one `not found` answer.
- Add `devops brain list` and `devops brain digest`, and so the MCP tools `brain_list` and `brain_digest`.
- Add three settings that stay `false`: `roadmap.brain.dense`, `roadmap.brain.collapse_duplicates` and `roadmap.brain.group_by_file`.
- Make the documents true: the module docstring of `brain_service.py`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`, `docs/CLI_REFERENCE.md`, `docs/commands/brain.md` and the project-brain skill and its copies.

The change alters what a consumer sees (two commands, one id form and settings), so it carries spec deltas.

## Capabilities

### Modified Capabilities
- `project-brain/service`

## Impact

- Code: `src/devops_cli/roadmap/{brain_service,brain_visibility}.py`, `src/devops_cli/commands/brain.py`, `src/devops_cli/config/{settings,defaults}.py`, `src/devops_cli/lang/en/help.py`.
- Tests: `tests/roadmap/test_brain_service.py`, `tests/roadmap/test_brain_visibility.py` (new), `tests/commands/test_brain_commands.py`, `tests/config/`, `tests/ai/mcp/test_mcp_tool_listing.py`.
- Live: none. The change reads the store with the `brain` and `brainmcp` users that #9691 made. It adds no key and no ACL line.
- #9693, #9694, #9695, #9696 and #9697 depend on this change and call its library functions.

## Feasibility

The premise holds at HEAD. Proof:

- `sed -n 607,619p src/devops_cli/roadmap/brain_service.py` shows the 4 sources in a fixed sequence with no deadline.
- `rg -n "brain_list|brain_digest" src tests` prints nothing, so the 2 tools do not exist.
- `rg -n "def entries_of" src/devops_cli/roadmap/brain_store.py` shows the reader of one scope that this change reuses.
- `rg -n "def bm25_scores" src/devops_cli/ai/lexical.py` shows the rank function.
- Dependencies #9678, #9640 and #9691 are closed. #9636 and #9643 are in `main` (ADR 0071 and ADR 0072).

One point is open until the work starts: whether the Qdrant and embedding clients take a per-call timeout. Task 4.1 reads their signatures first. If one cannot take a limit, the task stops and returns the item with the evidence. It does not add a thread wrapper, because a wrapper cannot stop a worker thread.

The change fits one pull request (size L in the issue): the library, the commands, the settings and the documents share the same tests and the same MCP snapshot.

## Existing Tool Considered

- BM25: `bm25_scores` of `src/devops_cli/ai/lexical.py`. No new rank library.
- Dense arm: `EmbeddingsEngine` and its caches, and the RRF fusion of `src/devops_cli/ai/rag/retriever.py`. No stored vector.
- Docs filters: the Qdrant payload filters of #9636.
- Store: the hashes of `valkey-roadmap`, read with `HGETALL`. No new store.
- mem0 was rejected by the alternatives check and by ADR 0072: it has no caller visibility table, no tier deadline, no cross-harness digest and no deny records.
- Build cost: about 2 M tokens and 2 agent-days (issue size L).

Code that the change deletes: none. #9694 deletes the workstation-only path of `brain_index_for` and the docstring lines about it.
