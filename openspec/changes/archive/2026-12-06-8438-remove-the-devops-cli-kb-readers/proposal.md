# Proposal

## Why

The RAG drift check reports knowledge-base drift for every project when Qdrant is reachable, so `devops ai rag drift` warns of a drifted knowledge base and `devops_cli_rag_drift_detected` stays 1 on a tree with no drift (#8438). No code writes the Qdrant project `devops-cli-kb` after PR #7670 (commit `806b1b4c9`): the knowledge base is indexed from the repository tree, and the readers of the old project stay in the code.

## What Changes

- `RAGDriftDetector.detect_drift` reads no `devops-cli-kb` point and compares no knowledge-base digest. `RAGDriftReport` loses `kb_drift`, `installed_kb_digest` and `recorded_kb_digest`, so the JSON of `devops ai rag drift` and of the MCP tool `ai_rag_drift` loses the three keys. `_check_qdrant_kb_digest_drift` and the `kb_drift` branch of `detect_drift` go, with the warning of `_render_drift_report` that prints "Knowledge base index digest in Qdrant has drifted from installed KB.".
- `devops ai rag status` loses the "KB Digest" column of the collections table, and its row makes no scroll for a digest. **BREAKING** for a reader of that table.
- The analogy retriever of `devops ai research analogies` reads only the bundled knowledge-base articles and makes no Qdrant read. `_fetch_kb_points_from_qdrant` goes, with the `qdrant`, `embedder` and `docs_collection` parameters of `AnalogicalPatternRetriever`, and `_resolve_qdrant_client` of `src/devops_cli/commands/ai_research.py`.
- `devops ai rag index-kb` goes, with `plan_ai_rag_index_kb`, `index_knowledge_base`, and the help texts `index_kb` and `include_kb` of `RAGCommandHelp`. **BREAKING** for a caller of the command.
- The option `--include-kb/--no-include-kb` of `devops ai rag index` goes, with the `include_kb` parameter of `plan_ai_rag_index`, of `WorkspaceIndexer.index_workspace`, and of `_collect_all_indexing_files`, and the `include_kb=False` call of `src/devops_cli/ai/rag/ingest.py`. **BREAKING** for a caller of the option.
- The `kb_digest` payload key of `_build_chunk_point` and the two visibility branches of the indexer that name the knowledge-base project go.
- `is_kb_rebuild_needed`, `_count_kb_points` and `_get_recorded_kb_digest` of `src/devops_cli/ai/rag/kb_sync.py` go. `ensure_knowledge_base_ready` keeps its one-time flag and its `devops_cli_rag_points` gauge.
- `CONST_RAG_KB_PROJECT` of `src/devops_cli/config/constants.py` goes.
- The descriptions of `devops_cli_rag_drift_score` and `devops_cli_rag_drift_detected` in `src/devops_cli/telemetry/instruments.py` lose the knowledge base. `docs/TELEMETRY.md` follows from `devops docs generate`.
- The test helper `seed_knowledge_base` of `tests/support/fakes/qdrant.py` goes with its eight calls, because no reader checks a digest any more.
- The change adds no code, no setting, no metric and no dependency. It deletes code.

## Capabilities

### New Capabilities

- `analogy-retrieval`: which nodes the cross-domain analogy retriever of `devops ai research analogies` reads.

### Modified Capabilities

- `rag-drift`: ADDS the requirement "The drift check reports only the tree and the git head", so a store with no `devops-cli-kb` point and a clean tree give no drift, and the report holds no knowledge-base field.
- `rag-status`: MODIFIES "Last Indexed shows the newest point of the collection", whose second scenario names the KB digest cell, and ADDS "The collections table holds no knowledge-base digest cell".
- `rag-index`: ADDS "The index command holds no knowledge-base option" and "The RAG command group holds no knowledge-base index command".

## Impact

- Code: `src/devops_cli/ai/rag/drift.py`, `src/devops_cli/ai/rag/indexer.py`, `src/devops_cli/ai/rag/kb_sync.py`, `src/devops_cli/ai/rag/ingest.py`, `src/devops_cli/ai/research/analogies.py`, `src/devops_cli/ai/ai_plans.py`, `src/devops_cli/commands/rag.py`, `src/devops_cli/commands/ai_research.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/telemetry/instruments.py`.
- Tests: `tests/ai/rag/test_index_drift.py`, `tests/ai/rag/test_knowledge_base_sync.py`, `tests/ai/rag/test_embedding_model_compatibility.py`, `tests/ai/rag/test_indexing_failure_and_resume.py`, `tests/ai/rag/test_multi_project_indexing.py`, `tests/ai/rag/test_rag_point_provenance.py`, `tests/ai/rag/test_workspace_indexing.py`, `tests/ai/research/test_ai_research_analogies.py`, `tests/ai/test_ai_plans_configured_urls.py`, `tests/ai/test_kb.py`, `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`, `tests/commands/test_ai_rag_commands.py`, `tests/commands/test_ai_rag_ingest_analyze_dry_run.py`, `tests/commands/test_ai_retrieve_rag_context.py`, `tests/security/test_builtin_tools.py`, `tests/support/fakes/qdrant.py`.
- Documents: `docs/commands/ai.md`, `docs/MCP_TOOLS.md` and `docs/CLI_REFERENCE.md` from `devops docs generate`, `docs/TELEMETRY.md` from the same command, and `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md` by hand.
- No manifest, no workflow, no setting and no dependency changes. `CHANGELOG.md` stays as release-please writes it.

## Feasibility

The premise holds on the branch of this plan, whose `origin/main` is at `241bf02cf` and which holds the scaffold of this change:

- `git log --oneline -1 806b1b4c9` gives `feat(ai): carry commit and document class on RAG points (#7670)`. `git rev-list --count 806b1b4c9..HEAD -- src/devops_cli/ai/knowledge_base/` gives 22: the installed digest moved 22 times after the writer went, so a stored digest can never equal it again.
- `index_knowledge_base` (`src/devops_cli/ai/rag/indexer.py:1207-1223`) returns zero counts and writes no point. `tests/commands/test_ai_rag_commands.py:160-168` asserts that `devops ai rag index-kb` prints `Indexed 0 KB file(s)` and leaves the store empty.
- The only writer of the `kb_digest` payload key is `_build_chunk_point` (`src/devops_cli/ai/rag/indexer.py:540-541`), and it writes that key only for a chunk of the knowledge-base project. `index_knowledge_base` builds no chunk, so no point of `devops-cli-kb` is written.
- A probe of the plan run indexes a tree of one file with `FakeQdrantClient` and `FakeEmbedder`, holds no `devops-cli-kb` point, and calls `RAGDriftDetector.detect_drift`. It prints `kb points in store: []`, `kb_drift: True drift_score: 0.0 git_drift: False stale: [] new: []`. The false drift is the condition `return bool(inst_digest)` of `src/devops_cli/ai/rag/drift.py:256`, and `drifted = drift_score > 0 or git_drift or kb_drift` of line 353 turns it into the gauge value 1.
- `git grep -c CONST_RAG_KB_PROJECT -- src` gives 16 references in 6 files: `drift.py` 4, `indexer.py` 4, `kb_sync.py` 3, `analogies.py` 2, `commands/rag.py` 2, `config/constants.py` 1.
- `git grep -n -e CONST_RAG_KB_PROJECT -e kb_drift -e kb_digest -e include_kb -- src` gives 54 lines in 9 files. The census of the readers, and the decision of each one:
  - `src/devops_cli/config/constants.py`: the constant. Removed.
  - `src/devops_cli/ai/rag/drift.py`: the digest check, the report fields and the score floor. Removed.
  - `src/devops_cli/ai/rag/indexer.py`: the `kb_digest` payload key, the visibility branches, `index_knowledge_base`, `include_kb`. Removed.
  - `src/devops_cli/ai/rag/kb_sync.py`: three digest readers. Removed.
  - `src/devops_cli/ai/research/analogies.py`: the Qdrant read. Removed.
  - `src/devops_cli/commands/rag.py`: the digest cell, the digest warning, the `index-kb` command, the option. Removed.
  - `src/devops_cli/ai/ai_plans.py`: the `include_kb` parameter of `plan_ai_rag_index` and `plan_ai_rag_index_kb`. Removed.
  - `src/devops_cli/lang/en/help.py`: `index_kb` and `include_kb`. Removed.
  - `src/devops_cli/ai/rag/ingest.py`: one `include_kb=False` call. Removed.
- `git grep -n -e is_kb_rebuild_needed -e _count_kb_points -e _get_recorded_kb_digest -- src tests` gives `src/devops_cli/ai/rag/kb_sync.py` and `tests/ai/rag/test_knowledge_base_sync.py` only, so no product caller reads a digest through `kb_sync`.
- `git grep -n -e index-kb -e plan_ai_rag_index_kb -e index_knowledge_base -e index_kb -e include_kb -- src` gives 24 lines in `src/`. The same names hold 41 lines outside `src/`: 11 test files, and the generated documents `docs/commands/ai.md:1241` (the option) and `docs/commands/ai.md:1246-1251` (the command), `docs/MCP_TOOLS.md:513` and `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json:932`.
- The tree drift check already covers the knowledge base, because `src/devops_cli/ai/knowledge_base/` is a folder of the tree that `collect_files` walks.
- Unverified: the state of the live Qdrant store. The plan run reads no store, and #6578 purges the stale points as an agent step. The change does not need that purge, because it removes the reader that reports the drift.

## Existing Tool Considered

The alternatives check of 2026-12-04 in the issue body gives the verdict `none`. It names two tools, `vulture` and `rathi-yash/Deadcode-Detective`, and rejects both: `vulture` finds unused code but cannot decide that a reader of one Qdrant project is dead, and the other tool is a demonstration project. No tool removes a legacy project reader, a no-op command or a no-op option. The change builds no replacement, so it costs 0 tokens and 0 minutes to build, keep and fix. It deletes these internal parts:

- `_check_qdrant_kb_digest_drift` and the three `kb_drift` fields of `RAGDriftReport`.
- The `kb_drift` warning of `_render_drift_report` and the "KB Digest" cell of `_render_collection_row`.
- `_fetch_kb_points_from_qdrant`, `_resolve_qdrant_client` and the three parameters of `AnalogicalPatternRetriever`.
- The command `index-kb`, `plan_ai_rag_index_kb`, `index_knowledge_base`, the help texts `index_kb` and `include_kb`, and the option `--include-kb`.
- `is_kb_rebuild_needed`, `_count_kb_points`, `_get_recorded_kb_digest` and `seed_knowledge_base`.
- `CONST_RAG_KB_PROJECT`.
