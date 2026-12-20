# Tasks

## 1. Settings of the tiers (behavior)

Kind: behavior. Reads: `src/devops_cli/config/settings.py` (`RoadmapBrainConfig`), `tests/roadmap/test_roadmap_limit_classes.py`.
Changes: `src/devops_cli/config/defaults.py`, `src/devops_cli/config/settings.py`, `tests/config/test_roadmap_brain_tiers.py` (new), `tests/roadmap/test_roadmap_limit_classes.py`, `tests/security/test_config_declarations.py`, `docs/CONFIGURATION.md`, `docs/ENV_VARS.md`.

- [x] 1.1 Add the failing tests in `tests/config/test_roadmap_brain_tiers.py`. They assert the defaults (`tier_timeout_seconds` 2, `embed_timeout_seconds` 3, `server_budget_seconds` 8, `dense`, `collapse_duplicates` and `group_by_file` false), and that `tier_timeout_seconds` of 8 with `server_budget_seconds` of 8 is refused.
  - Verification: `$ uv run pytest -n 2 tests/config/test_roadmap_brain_tiers.py`
- [x] 1.2 Add the `DEFAULT_ROADMAP_BRAIN_*` constants, the 6 fields and the validator. Give each constant a row in `tests/roadmap/test_roadmap_limit_classes.py`. Declare the variables in `tests/security/test_config_declarations.py`. Regenerate `docs/CONFIGURATION.md` and `docs/ENV_VARS.md`.
  - Verification: `$ uv run pytest -n 2 tests/config/test_roadmap_brain_tiers.py tests/roadmap/test_roadmap_limit_classes.py tests/security/test_config_declarations.py`

## 2. One visibility function (behavior)

Kind: behavior. Reads: `src/devops_cli/roadmap/brain_store.py` (`Caller`, `GateOrigin`), `src/devops_cli/roadmap/brain_service.py` (`_can_read_shared_index`).
Changes: `src/devops_cli/roadmap/brain_visibility.py` (new), `tests/roadmap/test_brain_visibility.py` (new).

- [x] 2.1 Add the failing tests. One test for each caller class of the issue: workstation of a private repository, workstation of a public repository (no private entry by default, a private entry only when the call names a private scope, marked), workstation start digest (own entries of other harnesses, `gate_private` false for a public repository), job digest of a public repository, job digest of a private repository, and public output. One test that a note that only names another repository can become public.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/test_brain_visibility.py`
- [x] 2.2 Implement `Reader` and `allowed_visibility`.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/test_brain_visibility.py`

## 3. The entries tier and the hit form (behavior)

Kind: behavior. Reads: `src/devops_cli/roadmap/brain_service.py`, `src/devops_cli/roadmap/brain_store.py` (`entries_of`, `rev_key`), `src/devops_cli/ai/lexical.py`.
Changes: `src/devops_cli/roadmap/brain_service.py`, `tests/roadmap/test_brain_service.py`, `tests/support/fakes/valkey.py` if the fake lacks `HGETALL` of `brain-rev`.

- [x] 3.1 Add the failing tests with a fake tier: a rev change reloads only that scope; a `purged_at` change reloads at once; only the caller's own pending entries appear; a decision entry carries the claim mark in search; a body with a code fence or with a payload in the U+E0000 block stays inside its data block; an entry with an injection mark or an action-text mark shows in an explicit search, marked; a hit holds the fields tier, id, title, snippet, links, kind, decision mark, visibility, validity, state, review_state and origin_class; the entry cache holds at most the 11 MiB budget; the entries are in BM25 order and the dense arm makes no embedding call by default.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/test_brain_service.py -k "entries or claim or fence or pending"`
- [x] 3.2 Implement the entries tier, the rank with `bm25_scores`, the filter and the hit form.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/test_brain_service.py`

## 4. Time limits of the tiers (behavior)

Kind: behavior. Reads: `src/devops_cli/ai/rag/retriever.py`, `src/devops_cli/ai/rag/embeddings.py`, `src/devops_cli/config/defaults.py` (`DEFAULT_QDRANT_TIMEOUT_SECONDS`).
Changes: `src/devops_cli/roadmap/brain_service.py`, the Qdrant and embedding client call sites, `tests/roadmap/test_brain_service.py`.

- [x] 4.1 Read the signatures of the Qdrant and embedding calls. If one cannot take a per-call limit, stop and return the item with the evidence. Write no thread wrapper.
  - Verification: `$ rg -n "timeout" src/devops_cli/ai/rag/retriever.py src/devops_cli/ai/rag/embeddings.py`
- [x] 4.2 Add the failing test: a stalled fake Qdrant gives `unavailable` for the docs tier within `tier_timeout_seconds`, and the call returns the entries.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/test_brain_service.py -k stalled`
- [x] 4.3 Run the tiers in parallel under `server_budget_seconds` and pass the limits to the clients.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/test_brain_service.py`

## 5. Show, list and digest (behavior)

Kind: behavior. Reads: `src/devops_cli/commands/brain.py`, `src/devops_cli/ai/mcp/generator.py`, `tests/ai/mcp/test_mcp_tool_listing.py`.
Changes: `src/devops_cli/commands/brain.py`, `src/devops_cli/roadmap/brain_service.py`, `src/devops_cli/lang/en/help.py`, `tests/commands/test_brain_commands.py`, `tests/ai/mcp/test_mcp_tool_listing.py` (snapshot), `tests/ai/mcp/test_mcp_domain_hydration.py`.

- [ ] 5.1 Add the failing tests: `show` gives the same `not found` for an unknown id and for an entry that the caller cannot read; `show` reads `entry:<id>` and `proposal:<id>`; `list` with `client=self` and the fields `identifier,rev,state` returns the deny records of the client; a Claude Code entry of client `ws-1` appears in the Kilo and Antigravity digests of `ws-1` and not in its own Claude Code digest; a start digest holds no job entry, no curator entry and, for a public repository, no entry with `gate_private` true; a decision entry carries the claim mark in show and digest; an entry with an injection mark or an action-text mark stays out of the digest; a dry run of `show`, `list` and `digest` makes no request; `digest` orders by kind priority and then recency, puts `entry:<id>` on each line, cuts at `max_chars`, and refuses a `max_chars` above 8,000; `show` of `proposal:<id>` gives a proposal to its own client only.
  - Verification: `$ uv run pytest -n 2 tests/commands/test_brain_commands.py -k "show or list or digest"`
- [ ] 5.2 Implement the new ids of `show`, `brain list` and `brain digest`. Update the snapshot of the MCP tool listing for `brain_list` and `brain_digest`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_brain_service.py tests/ai/mcp/test_mcp_tool_listing.py tests/ai/mcp/test_mcp_domain_hydration.py tests/commands/test_brain_commands.py`

## 6. Switches that stay off (behavior)

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_service.py`, `tests/roadmap/test_brain_service.py`.

- [ ] 6.1 Add the failing tests: with the three settings at their default, the search makes no embedding call, collapses no near-duplicate and groups no file; with each one on, its arm runs (dense with RRF k=61, collapse, grouping by file).
  - Verification: `$ uv run pytest -n 2 tests/roadmap/test_brain_service.py -k "dense or collapse or group"`
- [ ] 6.2 Implement the dense arm through `EmbeddingsEngine`, the collapse and the grouping behind the settings.
  - Verification: `$ uv run pytest -n 2 tests/roadmap/test_brain_service.py`

## 7. Documents

- [ ] 7.1 Make the documents true: the module docstring of `brain_service.py` (tiers and visibility), `docs/CLI_REFERENCE.md` and `docs/commands/brain.md` for `brain list` and `brain digest`, and the project-brain skill `.agents/skills/project-brain/SKILL.md` with its copies under `.claude/skills/` and `.kilocode/skills/`.
  - Verification: `$ uv run devops docs generate && uv run devops docs check`
- [ ] 7.2 Run the gates.
  - Verification: `$ uv run pre-commit run --files $(git diff --name-only origin/main) && openspec validate 9692-brain-search-and-show-read-durable --strict`
