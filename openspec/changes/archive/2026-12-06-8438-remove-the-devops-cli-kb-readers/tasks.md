# Tasks

## 1. The drift report holds no knowledge-base field

Kind: behavior. Reads: `src/devops_cli/ai/rag/drift.py`, `src/devops_cli/commands/rag.py`, `src/devops_cli/telemetry/instruments.py`, `tests/ai/rag/test_index_drift.py`, `tests/ai/rag/test_knowledge_base_sync.py`, `tests/support/fakes/otlp.py`, `tests/support/fakes/qdrant.py`. Changes: `src/devops_cli/ai/rag/drift.py`, `src/devops_cli/commands/rag.py`, `src/devops_cli/telemetry/instruments.py`, `tests/ai/rag/test_index_drift.py`, `tests/ai/rag/test_knowledge_base_sync.py`, `docs/TELEMETRY.md`.

- [x] 1.1 In `tests/ai/rag/test_index_drift.py`, drop the `seed_knowledge_base` call and its import from the `indexer` fixture, which leaves a store with no `devops-cli-kb` point, and write `test_a_clean_tree_and_a_store_with_no_knowledge_base_point_have_no_drift(otlp, indexer, tmp_path)`. It indexes one file of `tmp_path`, calls `RAGDriftDetector.detect_drift`, and asserts that `report.drift_score` is 0.0, `report.git_commit_drift` is false, `report.stale_files` and `report.new_files` are `[]`, no key of `report.model_dump()` holds `kb`, and `[value for _attributes, value in otlp.points("devops_cli_rag_drift_detected")]` is `[0.0]`. The test fails on the base, where the gauge is 1.0, as the probe of the proposal gives `kb_drift: True drift_score: 0.0 git_drift: False`.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_index_drift.py` fails on the base
- [x] 1.2 In `src/devops_cli/ai/rag/drift.py`, delete `_check_qdrant_kb_digest_drift` (`:237-267`), so `_inspect_qdrant_drift` returns `list[str]` and holds no digest tuple, no `CONST_RAG_KB_PROJECT` branch and no score floor. Delete the `kb_drift`, `installed_kb_digest` and `recorded_kb_digest` fields of `RAGDriftReport`, the `kb_drift` term of `drifted` (`:353`), the `if kb_drift and self.project == CONST_RAG_KB_PROJECT` branch (`:350-351`), and the `knowledge_base_digest` and `CONST_RAG_KB_PROJECT` imports. In `src/devops_cli/commands/rag.py`, delete the warning `"Knowledge base index digest in Qdrant has drifted from installed KB."` of `_render_drift_report` (`:710`) and the `getattr(report, "kb_drift", False)` condition that guards it. In `src/devops_cli/telemetry/instruments.py`, drop the knowledge base from the description of `RAG_DRIFT_SCORE` (`:875-876`) and of `RAG_DRIFT_DETECTED` (`:882-883`), so the metric reads as the share of files and the git head only.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_index_drift.py` passes
- [x] 1.3 Delete `test_rag_drift_detects_kb_digest_drift` in `tests/ai/rag/test_knowledge_base_sync.py` (`:153-179`), which reads the three removed fields, and drop the `knowledge_base_digest` and `CONST_RAG_KB_PROJECT` imports of that file where no other test of it uses them.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_knowledge_base_sync.py` passes
- [x] 1.4 Regenerate the telemetry document from the new descriptions.
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run devops docs check`
  - Verification: `$ ! git grep -n -e "kb_drift" -e "kb_digest" -- src/devops_cli/ai/rag/drift.py src/devops_cli/telemetry/instruments.py docs/TELEMETRY.md`
  - Verification: `$ ! git grep -n -i "knowledge base" -- docs/TELEMETRY.md`

## 2. The collections table of `devops ai rag status` holds no digest cell

Kind: behavior. Reads: `src/devops_cli/commands/rag.py`, `tests/ai/rag/test_knowledge_base_sync.py`, `tests/support/fakes/qdrant.py`. Changes: `src/devops_cli/commands/rag.py`, `tests/ai/rag/test_knowledge_base_sync.py`.

- [x] 2.1 In `tests/ai/rag/test_knowledge_base_sync.py`, drop `"abcdef0123456789"` from the two row expectations of `test_rag_status_shows_the_time_of_the_newest_point` (`:247-259`) and of `test_rag_status_shows_no_index_time_when_qdrant_refuses_the_order` (`:284-287`), so each row holds one cell less. In `test_rag_status_table_displays_collection_metadata` (`:182`), replace the `kb_point` payload with `embedding_model` and `indexed_at` only, drop its `kb_digest` and `CONST_RAG_KB_PROJECT` keys, and delete the assertion that the output holds the digest.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_knowledge_base_sync.py` fails on the base
- [x] 2.2 In `src/devops_cli/commands/rag.py`, delete the second scroll of `_render_collection_row` that filters on `CONST_RAG_KB_PROJECT` (`:480-484`), the `kb_digest` cell of the returned row (`:496`), the `"KB Digest"` column of `_render_collections_table` (`:510`), and the local import of `CONST_RAG_KB_PROJECT` (`:455`). The row keeps the collection name, the point count, the embedding model, the dimension, the time and the status.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_knowledge_base_sync.py` passes
  - Verification: `$ uv run pytest -n 4 tests/commands/test_ai_rag_commands.py` passes

## 3. The analogy retriever reads only the bundled articles

Kind: behavior. Reads: `src/devops_cli/ai/research/analogies.py`, `src/devops_cli/commands/ai_research.py`, `tests/ai/research/test_ai_research_analogies.py`, `tests/support/fakes/qdrant.py`. Changes: `src/devops_cli/ai/research/analogies.py`, `src/devops_cli/commands/ai_research.py`, `tests/ai/research/test_ai_research_analogies.py`.

- [x] 3.1 In `tests/ai/research/test_ai_research_analogies.py`, delete `test_retriever_queries_existing_qdrant_seam` (`:239-282`), which asserts one scroll, and the helper `_seed_knowledge_base` (`:152-166`). Write `test_the_analogy_command_makes_no_qdrant_read(cli, qdrant, config)`, which configures a Qdrant URL, calls `qdrant.fail_operation("scroll_points")`, runs `cli(["ai", "research", "analogies", "--format", "json"])`, and asserts that the command exits 0, that `len(json.loads(result.stdout)) >= 1`, and that `[call for call in qdrant.calls if call[0] == "scroll_points"]` is `[]`. Drop the `_seed_knowledge_base` calls of `test_analogies_cli_format_json` (`:181`) and of `test_analogies_cli_format_yaml_and_markdown` (`:198`), and replace their `"Exponential Backoff & Retry Loop"` assertion with `len(data) >= 1`, because the bundled articles give the analogies of their own manuals. The new test fails on the base, which scrolls once.
  - Verification: `$ uv run pytest -n 4 tests/ai/research/test_ai_research_analogies.py` fails on the base
- [x] 3.2 In `src/devops_cli/ai/research/analogies.py`, delete `_fetch_kb_points_from_qdrant` (`:257-277`), the `__init__` of `AnalogicalPatternRetriever` (`:303-311`) with its `qdrant`, `embedder` and `docs_collection` parameters, the `qdrant_points` read of `retrieve_analogies` (`:326`), and the `CONST_RAG_KB_PROJECT` and `DEFAULT_RAG_DOCS_COLLECTION` imports. `retrieve_analogies` reads `_load_bundled_knowledge_base_nodes()` (`:338`) only. In `src/devops_cli/commands/ai_research.py`, delete `_resolve_qdrant_client` (`:728-736`), build `AnalogicalPatternRetriever()` at `:834`, and drop the `Any` import of that module. The command keeps its `try`/`except` around `retrieve_analogies`.
  - Verification: `$ uv run pytest -n 4 tests/ai/research/test_ai_research_analogies.py` passes
  - Verification: `$ uv run pytest -n 4 tests/commands/test_ai_rag_ingest_analyze_dry_run.py tests/commands/test_cli_format_adoption.py` passes

## 4. The RAG command group holds no knowledge-base index command or option

Kind: behavior. Reads: `src/devops_cli/commands/rag.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/ai/ai_plans.py`, `src/devops_cli/ai/rag/indexer.py`, `src/devops_cli/ai/rag/ingest.py`, `src/devops_cli/config/constants.py`, `tests/commands/test_ai_rag_commands.py`, `tests/ai/rag/test_knowledge_base_sync.py`. Changes: the same `src/` files, `tests/commands/test_ai_rag_commands.py`, `tests/ai/rag/test_knowledge_base_sync.py`, `tests/ai/rag/test_embedding_model_compatibility.py`, `tests/ai/rag/test_index_drift.py`, `tests/ai/rag/test_indexing_failure_and_resume.py`, `tests/ai/rag/test_multi_project_indexing.py`, `tests/ai/rag/test_rag_point_provenance.py`, `tests/ai/rag/test_workspace_indexing.py`, `tests/ai/test_ai_plans_configured_urls.py`, `tests/ai/test_kb.py`, `tests/commands/test_ai_rag_ingest_analyze_dry_run.py`, `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`, `docs/commands/ai.md`, `docs/MCP_TOOLS.md`, `docs/CLI_REFERENCE.md`.

- [x] 4.1 In `tests/commands/test_ai_rag_commands.py`, delete `test_index_kb_stores_no_duplicate_bundled_knowledge_base` (`:160-168`) and the `kb_ready` fixture (`:34`) with its four `@pytest.mark.usefixtures("kb_ready")` marks (`:170`, `:183`, `:196`, `:237`), which seed a point that no code reads. Write `test_the_group_holds_no_knowledge_base_index_command`, which asserts that `cli(["ai", "rag", "index-kb"])` exits 2 and its output holds `No such command 'index-kb'`, and `test_the_index_command_holds_no_knowledge_base_option`, which asserts that `cli(["ai", "rag", "index", "--include-kb", str(tmp_path)])` exits 2 and its output holds `No such option: --include-kb`. Drop `--no-include-kb` from its seven calls, and drop the `index-kb` entry of `test_a_missing_qdrant_address_stops_each_command_with_the_setting_to_set` and of `test_an_unreachable_qdrant_tip_names_a_deploy_command_the_cli_accepts`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_ai_rag_commands.py` fails on the base
- [x] 4.2 In `src/devops_cli/commands/rag.py`, delete the `index-kb` command `index_kb_cmd` (`:195-281`), the `--include-kb/--no-include-kb` option (`:85-91`) and its two `include_kb=` arguments (`:128`, `:173`). In `src/devops_cli/lang/en/help.py`, delete `index_kb` (`:2749`) and `include_kb` (`:2756`). In `src/devops_cli/ai/ai_plans.py`, delete `plan_ai_rag_index_kb` (`:512-532`) and the `include_kb` parameter of `plan_ai_rag_index` (`:492`). In `src/devops_cli/ai/rag/indexer.py`, delete `index_knowledge_base` (`:1207-1223`), `_collect_all_indexing_files` (`:250-255`) with the `rag.include_kb` attribute (`:1391`), the `include_kb` parameter of `index_workspace` and its call (`:1394`), the `kb_digest` parameter of `_build_chunk_point` (`:499`), the payload key `kb_digest` (`:540-541`), the `CONST_RAG_KB_PROJECT` visibility branch (`:1422-1423`), the `has_kb` line (`:1527-1528`), the `kb_digest=` argument (`:1549`) and the `CONST_RAG_KB_PROJECT` import (`:44`). Call `self.collect_files(root_dir)` at the site of `:1394`. In `src/devops_cli/ai/rag/ingest.py`, drop `include_kb=False` (`:269`). In `src/devops_cli/config/constants.py`, delete `CONST_RAG_KB_PROJECT` (`:3104`).
  - Verification: `$ uv run pytest -n 4 tests/commands/test_ai_rag_commands.py` passes
- [x] 4.3 Update the other tests that name a removed name: drop the `include_kb` argument from `tests/ai/rag/test_embedding_model_compatibility.py`, `tests/ai/rag/test_index_drift.py` (4 calls), `tests/ai/rag/test_indexing_failure_and_resume.py` (14 calls), `tests/ai/rag/test_multi_project_indexing.py` and `tests/ai/rag/test_workspace_indexing.py` (3 calls); delete `test_workspace_indexer_index_knowledge_base` in `tests/ai/test_kb.py` (`:48-65`), `test_indexing_the_workspace_and_the_knowledge_base_do_not_purge_each_other` in `tests/ai/rag/test_workspace_indexing.py` (`:66`), the `index_knowledge_base` call, its `include_kb=True` argument and its `CONST_RAG_KB_PROJECT` assertion in `test_knowledge_base_indexed_only_from_tree_copy` (`tests/ai/rag/test_rag_point_provenance.py:211-248`), and the `plan_ai_rag_index_kb` call of `tests/ai/test_ai_plans_configured_urls.py` (`:140`); drop the `index-kb` entry and its import from `tests/commands/test_ai_rag_ingest_analyze_dry_run.py` (`:46`, `:89`). In `test_chunk_point_records_metadata` (`tests/ai/rag/test_knowledge_base_sync.py:52-76`), index a project named `owner/repo` rather than `CONST_RAG_KB_PROJECT`, and assert `embedding_model` and `indexed_at` only, because the payload holds no `kb_digest`.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag tests/ai/test_kb.py tests/ai/test_ai_plans_configured_urls.py tests/commands/test_ai_rag_ingest_analyze_dry_run.py` passes
- [x] 4.4 Regenerate the documents and the MCP tool listing, then read the diff of each.
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run devops docs check`
  - Verification: `$ uv run pytest tests/ai/mcp/test_mcp_tool_listing.py --snapshot-update`
  - Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_tool_listing.py`

## 5. The knowledge-base sync holds no digest reader and the fake seeds no point

Kind: other. Reads: `src/devops_cli/ai/rag/kb_sync.py`, `tests/support/fakes/qdrant.py`, `tests/ai/rag/test_knowledge_base_sync.py`, `tests/commands/test_ai_retrieve_rag_context.py`, `tests/security/test_builtin_tools.py`. Changes: the same files.

- [x] 5.1 In `src/devops_cli/ai/rag/kb_sync.py`, delete `is_kb_rebuild_needed` (`:94-106`), `_get_recorded_kb_digest` (`:69-92`) and `_count_kb_points` (`:32-66`), and rewrite the module docstring, which promises a rebuild. `ensure_knowledge_base_ready` keeps its signature, its one-time flag and `_emit_rag_points_gauge`. Delete `test_is_kb_rebuild_needed_empty_and_mismatch` (`tests/ai/rag/test_knowledge_base_sync.py:79-104`) with them.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_knowledge_base_sync.py` passes
- [x] 5.2 Delete `seed_knowledge_base` (`tests/support/fakes/qdrant.py:469-495`) and its remaining calls at `tests/commands/test_ai_retrieve_rag_context.py:43` and `tests/security/test_builtin_tools.py:453`, `:507`, `:545` and `:567`. Drop the `CONST_RAG_KB_PROJECT` and `knowledge_base_digest` imports of `tests/support/fakes/qdrant.py` with the helper, and the `seed_knowledge_base` import of the two caller files.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_ai_retrieve_rag_context.py tests/security/test_builtin_tools.py` passes
  - Verification: `$ ! git grep -n -e "is_kb_rebuild_needed" -e "_count_kb_points" -e "_get_recorded_kb_digest" -e "seed_knowledge_base" -- src/ tests/`

## 6. The documents name no removed command

Kind: documents. Reads: `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md`, `docs/TELEMETRY.md`, `docs/commands/ai.md`. Changes: `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md`.

- [x] 6.1 In `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md`, drop `index-kb` from the sentence of line 17 that names the two writers of the index, so the sentence names `devops ai rag index` only, and drop `index-kb` from the list of line 65 that names the commands which exit 1 with an embedding error.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ ! git grep -n -i -e "kb digest" -e "kb_digest" -e "index-kb" -e "include-kb" -e "include_kb" -- docs/commands/ai.md docs/TELEMETRY.md src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md`

## 7. The checks of the change

Kind: other. Reads: the tree. Changes: none.

- [x] 7.1 Run the source greps of the acceptance criteria, the test suites that the item names and the hooks of the repository.
  - Verification: `$ ! git grep -n -e CONST_RAG_KB_PROJECT -e kb_drift -e kb_digest -e include_kb -- src`
  - Verification: `$ ! git grep -n -e CONST_RAG_KB_PROJECT -e include_kb -e index_knowledge_base -e plan_ai_rag_index_kb -e index-kb -e seed_knowledge_base -- tests`
  - Verification: `$ ! git grep -n -e "CONST_RAG_KB_PROJECT" -- src/devops_cli/config/constants.py`
  - Verification: `$ uv run pytest -n 4 tests/ai/rag tests/ai/research tests/commands/test_ai_rag_commands.py`
  - Verification: `$ make lint`
  - Verification: `$ uv run pre-commit run --from-ref origin/main --to-ref HEAD`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run devops ai rag drift --format json` in a checkout of `main` with Qdrant reachable, and post the JSON object and the value of `devops_cli_rag_drift_detected` in one comment on the item; the check passes when the object holds no `kb_drift`, `installed_kb_digest` or `recorded_kb_digest` key and the gauge of a clean tree is 0.
- Pending an agent: after the merge, run `git grep -n -e CONST_RAG_KB_PROJECT -e kb_drift -e kb_digest -e include_kb -- src` in a checkout of `main` and post its output in the same comment; the check passes when the command prints nothing.
- #6578 purges the stale `devops-cli-kb` points of the live Qdrant as an agent step; it holds no pull request, and the order of it and this change does not matter, because this change removes the reader that reports the drift.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
