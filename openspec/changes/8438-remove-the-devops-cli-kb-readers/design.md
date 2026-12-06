# Design

The counts and the line numbers are a snapshot of the branch of this plan, whose `origin/main` is at `241bf02cf`, plus the scaffold of this change. The implement step measures them again after a rebase. The change deletes code, so it adds no module and no test helper.

## Context

See the proposal for the motivation. These are the facts that shape the approach:

- The Qdrant project `devops-cli-kb` has no writer after PR #7670 (`806b1b4c9`). `index_knowledge_base` (`src/devops_cli/ai/rag/indexer.py:1207-1223`) returns zero counts, and `_build_chunk_point` writes the payload key `kb_digest` only for a chunk of that project (`src/devops_cli/ai/rag/indexer.py:540-541`).
- The knowledge-base files are files of the tree under `src/devops_cli/ai/knowledge_base/`, so `WorkspaceIndexer.collect_files` walks them and the tree drift score and `git_drift` cover them.
- `_check_qdrant_kb_digest_drift` (`src/devops_cli/ai/rag/drift.py:237-267`) returns `bool(inst_digest)` when the store holds no point of the project (`:256`), and `detect_drift` folds that value into `drifted = drift_score > 0 or git_drift or kb_drift` (`:353`), which it sends as the gauge `devops_cli_rag_drift_detected` (`:354`).
- A probe of the plan run indexes a tree of one file with `FakeQdrantClient` and `FakeEmbedder`, adds no `devops-cli-kb` point, and calls `RAGDriftDetector.detect_drift`. It prints `kb points in store: []`, `kb_drift: True drift_score: 0.0 git_drift: False stale: [] new: []`.
- `git grep -n -e CONST_RAG_KB_PROJECT -e kb_drift -e kb_digest -e include_kb -- src` gives 54 lines in 9 files, and `git grep -n -e index-kb -e plan_ai_rag_index_kb -e index_knowledge_base -e index_kb -e include_kb -- src` gives 24 lines.

## Goals / Non-Goals

**Goals:**

- The drift check reports drift only for the files of the tree and the git head, so a clean tree with a reachable store gives 0.
- The source holds no reader of the `devops-cli-kb` project and no `index-kb` command or `--include-kb` option.
- The analogy retriever reads one source: the bundled articles.

**Non-Goals:**

- A Qdrant read of the tree points under the knowledge base for the analogies. The issue rejects it.
- The live purge of the stale points of #6578. It is an agent step with no pull request, and it does not gate this change.
- A removal of `knowledge_base_digest` (`src/devops_cli/ai/kb.py:51`). See the decisions.
- Any new setting, metric or dependency.

## Decisions

- **The drift check reads the tree, the index cache and the git head only.** The three digest fields and `_check_qdrant_kb_digest_drift` go, with the score floor `if kb_drift and self.project == CONST_RAG_KB_PROJECT: drift_score = max(drift_score, 1.0)` (`src/devops_cli/ai/rag/drift.py:350-351`) and the warning of `_render_drift_report` (`src/devops_cli/commands/rag.py:710`). The knowledge-base files are files of the tree, so the score and `git_drift` still report a changed manual. The probe above gives the false drift of the base, and gives 0 after the change.
- **`RAGDriftReport` loses the three fields rather than keeping them at a default.** No code of the repository reads them outside `src/devops_cli/ai/rag/drift.py` and `src/devops_cli/commands/rag.py` (`git grep -n kb_drift -- src`). The JSON of `devops ai rag drift` and of the MCP tool `ai_rag_drift` follows `RAGDriftReport.to_dict()`, which returns `model_dump()` (`src/devops_cli/ai/rag/drift.py:55-57`), so the two outputs lose the keys with no other edit. The project is pre-1.0 and keeps no shim (CONTRIBUTING.md, "Zero Zombie Code & Legacy Remnants").
- **The collections table of `devops ai rag status` loses its "KB Digest" column.** `_render_collection_row` makes a second scroll with `filter_payload={"project_name": CONST_RAG_KB_PROJECT}` for the digest (`src/devops_cli/commands/rag.py:480-484`), returns it as the fifth cell (`:496`), and `_render_collections_table` names the column (`:510`). The row keeps its other cells, and the column list goes to Collection, Points, Embedding Model, Dimension, Last Indexed and Status. The assertions of `test_rag_status_shows_the_time_of_the_newest_point` (`tests/ai/rag/test_knowledge_base_sync.py:247-259`) and of `test_rag_status_shows_no_index_time_when_qdrant_refuses_the_order` (`:284-287`) lose one cell each: the helper `_collection_row` splits the line at spaces, so the time stamp counts as two cells.
- **`_inspect_qdrant_drift` returns the stale list, not a tuple of four values.** Its only remaining work is the store-level staleness check: when the store holds no point of the project and the tree holds a file, each file is stale. The signature goes from `-> tuple[list[str], bool, str | None, str | None]` (`src/devops_cli/ai/rag/drift.py:275`) to `-> list[str]`, and the `kb_drift` branch that marks each active file stale for the knowledge-base project (`:299-300`) goes with it.
- **The analogy retriever reads the bundled articles only.** `retrieve_analogies` already reads `_load_bundled_knowledge_base_nodes()` when the scroll gives no point (`src/devops_cli/ai/research/analogies.py:326-338`), and #6578 leaves no point. `_fetch_kb_points_from_qdrant` (`:257-277`) goes with the `CONST_RAG_KB_PROJECT` and `DEFAULT_RAG_DOCS_COLLECTION` imports of the module.
- **`AnalogicalPatternRetriever` holds no state.** `qdrant`, `embedder` and `docs_collection` (`src/devops_cli/ai/research/analogies.py:303-311`) have no reader after the change, so the constructor goes and the command builds `AnalogicalPatternRetriever()`. `_resolve_qdrant_client` of `src/devops_cli/commands/ai_research.py:728-736` has one caller, `:833`, so it goes too, with the `Any` import of that module. The command keeps its `try`/`except` around `retrieve_analogies`, because the clustering and the article read can still raise.
- **`ensure_knowledge_base_ready` keeps its signature, its one-time flag and its gauge.** It sends `devops_cli_rag_points` for the docs and code collections (`src/devops_cli/ai/rag/kb_sync.py:145-152`), and a caller passes both collections (`src/devops_cli/ai/tools/builtin_tools.py:406`). Only `is_kb_rebuild_needed`, `_count_kb_points` and `_get_recorded_kb_digest` (`:32-106`) go, with the module docstring that promises a rebuild.
- **`knowledge_base_digest` stays.** It is a public helper of `src/devops_cli/ai/kb.py` (listed in its `__all__`, `:786`), a test covers it (`tests/ai/rag/test_knowledge_base_sync.py:35-50`), it reads a local folder and it holds no Qdrant reader. Its removal is outside this item.
- **`_collect_all_indexing_files` goes.** Its body is `del include_kb; return collector(root_dir)` (`src/devops_cli/ai/rag/indexer.py:250-255`), so `index_workspace` calls `self.collect_files(root_dir)` and the `rag.include_kb` trace attribute (`:1391`) goes.
- **`index_workspace` loses `include_kb` from its signature.** The callers are `src/devops_cli/ai/rag/ingest.py:269` and the tests; `src/devops_cli/commands/rag.py:128` and `:173` pass it from the option. `plan_ai_rag_index` loses the parameter at `src/devops_cli/ai/ai_plans.py:492`.
- **The visibility branch of the indexer goes.** `if c.project_name == CONST_RAG_KB_PROJECT: c.visibility = "public"` (`src/devops_cli/ai/rag/indexer.py:1422-1423`) has no chunk to serve, because no chunk holds that project. The `elif visibility:` branch stays and becomes the `if`.
- **The `kb_digest` payload key goes from `_build_chunk_point` and its caller.** The parameter (`:499`) and the two lines that compute it (`:1527-1528`, `:1549`) go with the key (`:540-541`). No point of the store holds the key after the change, so a reader of it would read nothing.
- **`seed_knowledge_base` and its calls go.** The helper (`tests/support/fakes/qdrant.py:469-495`) writes one point with the installed digest so that `is_kb_rebuild_needed` finds the knowledge base current. After the change no code reads that point. Its calls are `tests/ai/rag/test_index_drift.py:22`, `tests/commands/test_ai_rag_commands.py:34` (the `kb_ready` fixture), `tests/commands/test_ai_retrieve_rag_context.py:43` and `tests/security/test_builtin_tools.py:453`, `:507`, `:545` and `:567`. The `kb_ready` fixture and its four `usefixtures` marks go with it.
- **The new test reads the gauge through the `otlp` fixture.** `otlp.points("devops_cli_rag_drift_detected")` gives the `(attributes, value)` pairs of the gauge (`tests/support/fakes/otlp.py:301-305`, `:327`). The value is 1.0 on the base and 0.0 after the change, so the test fails on the base without a new fake and without a network.
- **The tests that prove the no-op go with the code.** `test_index_kb_stores_no_duplicate_bundled_knowledge_base` (`tests/commands/test_ai_rag_commands.py:160`), `test_workspace_indexer_index_knowledge_base` (`tests/ai/test_kb.py:48`), and `test_indexing_the_workspace_and_the_knowledge_base_do_not_purge_each_other` (`tests/ai/rag/test_workspace_indexing.py:66`) assert that a deleted method writes nothing. `test_knowledge_base_indexed_only_from_tree_copy` (`tests/ai/rag/test_rag_point_provenance.py:211-248`) keeps its point: it proves that the knowledge base is indexed under the tree project only, so it loses the `include_kb=True` argument, the `index_knowledge_base` call and the `CONST_RAG_KB_PROJECT` assertion, and keeps the rest.
- **The removed command and option are proven by their usage error.** `devops ai rag index-kb` and `devops ai rag index --include-kb <path>` exit 2 with `No such command 'index-kb'` and `No such option: --include-kb`, which the plan run confirms on the base for a name that the CLI does not hold. The two tests replace the entries of `test_a_missing_qdrant_address_stops_each_command_with_the_setting_to_set` and of `test_an_unreachable_qdrant_tip_names_a_deploy_command_the_cli_accepts` that name `index-kb`.
- **The documents follow the tools.** `docs/commands/ai.md`, `docs/MCP_TOOLS.md` and `docs/CLI_REFERENCE.md` come from `uv run devops docs generate` (`src/devops_cli/docs/generator.py:76`, `:1801`), and `docs/TELEMETRY.md` comes from the same command and the descriptions of `src/devops_cli/telemetry/instruments.py:871-884`. The MCP listing snapshot is regenerated with `--snapshot-update` (`tests/ai/mcp/test_mcp_tool_listing.py:10-16`).
- **The knowledge-base task document is edited by hand.** `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md:17` names `index-kb` as a writer of the index, and `:65` lists it among the commands that exit 1 with an embedding error. Both sentences lose the name.

## Risks / Trade-offs

- **A caller outside the repository reads a removed JSON key** → the field goes with no shim, as the pre-1.0 rule allows. No file of the repository reads it (`git grep -n kb_drift -- src tests`), so the review holds the evidence that no internal consumer breaks.
- **A test seeds the knowledge-base point for another reason than the rebuild check** → the helper docstring names that one reason, and the plan runs the four test files that call it. A test that asserts a point count that the seed changed fails, and the implement step updates it.
- **The MCP listing snapshot keeps `include_kb`** → `tests/ai/mcp/test_mcp_tool_listing.py` fails until the snapshot is regenerated. The group that removes the option regenerates it and runs the test again.
- **`devops ai rag drift --fail-on-drift` changes its exit status** → it does not: the command exits on `drift_score` and `git_commit_drift` only (`src/devops_cli/commands/rag.py:771`). The drift score still covers the knowledge-base files as files of the tree.
- **A user asks why the knowledge base has no index command** → the knowledge base is a folder of the repository, so `devops ai rag index` indexes it, and the documents say so. The KB task document names that command.
- **The tree drift score of a project whose tree holds no knowledge-base file** → it reports no knowledge-base drift, which is correct: the project holds none.

## Open Questions

None. The two open points of the item are decided above: the analogy retriever reads the bundled articles only, and the live purge of #6578 does not gate the change because the reader goes. A consumer outside the repository that reads the removed JSON keys is not verifiable from the repository; the pre-1.0 rule accepts that break.
