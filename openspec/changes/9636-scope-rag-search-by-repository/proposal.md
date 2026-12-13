# Proposal: A RAG search sees public points and the task repository, and one collection serves it

## Why

Issue #9636. RAG keeps one Qdrant collection, `devops_rag`. Public and private repositories share it. Three problems remain.

1. **Access is not scoped.** `SemanticRetriever.search` has one rule (`src/devops_cli/ai/rag/retriever.py:64-89`). With no `project`, it hides private points. With a `project`, it returns that project alone and checks no visibility. Any caller that names a project reads a private repository. The `rag_search` agent tool takes `project` from the model. The MCP tool `ai_rag_query` and `devops rag query -p` do the same. The task repository never reaches the search. A test on the live server (Qdrant 1.20.3) showed a second leak class: one prefetch with no filter returned 20 private hits in 100.
2. **Dead layers stay.** The code and docs collection pair is one value, but about 110 references in 12 source files still treat it as two. The live store holds the frozen collections `devops_code` (86,660 points) and `devops_docs` (164,741 points). Nothing writes them since 2026-12-04. The `rag_search` tool reads them (`src/devops_cli/ai/tools/builtin_tools.py:377-398`), so it returns stale hits. The alias cutover (`switch_rag_alias`, `update_alias`) has no caller. Qdrant cannot give an alias the name of a real collection, so it cannot work as built. Other dead code: the `reranker.py` stub, `rerank_score`, `rank_factors`, `fused_score`, `IndexStats`, the `kb_sync` gauge, five underscore aliases and unread help and message strings. The setting `ai.rag.score_threshold` and the option `--min-score` do nothing on the hybrid path. The knowledge-base article `qdrant_client.md` teaches `client.search`, which `qdrant-client` 1.20.1 does not have.
3. **Measured waste.** The numbers come from the live collection (164,297 points):
   - The hybrid query fetches 50 hits with the full payload, then keeps 5: 103 ms and 168,479 bytes. With limit 5 and a payload include-list: about 80 ms and 8,597 bytes.
   - `list_project_names` scrolls every point to find 9 names: 14.9 s. A facet call gives the same names in 0.05 s.
   - The project brain filters `doc_class` after the search. It keeps 1.4 of 5 hits on average, and 0 for 2 of 8 queries.
   - A missing collection returns an empty list with no log (`qdrant.py:946-950`). A caller cannot tell "no hits" from "no index". This hid the `rag_search` defect.

## What Changes

- **Access rule.** A search sees the public points and the points of the task repository. The filter is `must[ should[visibility = public, project_name = <task repository>] ]`. It sits inside each prefetch of the fusion query, and the root of the query holds no filter. A point with no `visibility`, or with another value, stays hidden unless it belongs to the task repository. `project` stays as a narrowing filter that joins by AND, so it cannot widen access. The `QdrantClient` filter language gets `any_of` and `match_any`.
- **Task repository.** The new `src/devops_cli/ai/rag/scope.py` holds `task_repository()`. It takes no argument. It reads `current_repo()`, then the setting `service.github_app.token_repository`, and gives the spelling of `service.repos`. No caller, tool, MCP option or CLI option sets it. `rag_search` has no `project` argument. The project brain passes `project` and `doc_classes` only. The cache key of `investigate_rag_context` holds the task repository.
- **One collection argument.** `rag_collection_name(settings)` replaces `rag_collection_names()`. `RagComponents`, `WorkspaceIndexer` and `SemanticRetriever` take one `collection`. The options `--collection` and `--min-score` leave `rag index`, `rag query`, `rag clear`, `rag ingest` and the MCP tools `ai_rag_index` and `ai_rag_query`. The setting `ai.rag.score_threshold` and its variable `DEVOPS_CLI_AI_RAG_SCORE_THRESHOLD` leave the settings.
- **Typed errors.** `search_points` raises `QdrantCollectionNotFoundError` on HTTP 404. `rag_search`, `devops rag query`, the project brain, the investigator, the library search and the research search each decide what a missing index means. A search that Qdrant fails raises, and no failure reads as "no hit".
- **Query cost.** The hybrid fetch limit equals `k`, and `with_payload` is an include-list of the fields that the reader uses. `doc_classes` is a server-side filter. `QdrantClient.facet` gives the project names. The stored-state scroll uses a page of 10,000 points.
- **Visibility of written points.** `devops rag index` takes the visibility of a GitHub checkout from GitHub, and a failed read gives `private`. `update_points_visibility` raises on a failed write, and the pass of that repository fails. A Qdrant failure with a transient cause makes the ingest pass exit 75.
- **Deleted code.** The change deletes `switch_rag_alias`, `update_alias`, `DEFAULT_RAG_ALIAS_*`, `DEFAULT_RAG_COLLECTION`, `DEFAULT_RAG_DOCS_COLLECTION`, `src/devops_cli/ai/rag/reranker.py`, `src/devops_cli/ai/rag/kb_sync.py` with its cooldown constant and the gauge `devops_cli_rag_points`, `IndexStats`, `get_stats`, `knowledge_base_digest`, `load_kb_article`, `rank_factors`, `rerank_score`, `fused_score`, the underscore aliases of `ingest.py`, the duplicate keys of the `index_workspace` result, the lazy facade of `ai/rag/__init__.py`, the unread help and message strings, the `LibraryVectorStore` duck-typing for test doubles, and the tests of the deleted code.
- **Documents.** The generated references, the knowledge-base articles and the example configuration lose the removed names. The pull request regenerates the references with `devops docs generate`.
- **Live data.** After the merge and the roll-out, an agent deletes the frozen collections `devops_code` and `devops_docs` from the live store. It does so only after `devops_rag` holds every configured repository (a step under "Workflow follow-up" in `tasks.md`).

The change alters commands, options, messages, the MCP tool schema, a setting, a metric and the result of a search, which a consumer observes. So it carries spec deltas.

## Capabilities

### New Capabilities

- `rag-access-scope`: the access filter, the source of the task repository, the narrowing `project`, the typed error for a collection that does not exist, the query shape that keeps a search small, and the facet for project names.

### Modified Capabilities

- `rag-dense-bm25-fusion`: one collection with no alias, and a fused query with `k` results, an include-list payload and no score threshold. The eval-gated alias switch is removed.
- `rag-fusion-order`: the requirement about the reranker module is removed, and a search result holds its chunk and its score only.
- `rag-index`: one collection for code and documents, state reads in pages of 10,000 points, and the visibility that `devops rag index` stores for a GitHub checkout.
- `rag-drift`: an auto-sync keeps the visibility that the store holds, and a project that the store does not hold is `private`.
- `rag-ingest`: one collection, a failed visibility write fails the pass, a transient Qdrant failure exits 75, and the unscoped search requirement is removed.
- `rag-status`: the rows name `devops_rag`.
- `ai-gateway-rag-routes`: the dry-run plans use `rag_collection_name` and plan the real hybrid request, and the RAG commands hold no collection option and no score cutoff.
- `config-commands`: the setting `ai.rag.score_threshold` leaves the variable list and the setting reader scenarios.
- `project-brain/service`: the docs search asks Qdrant for the allowed document classes.
- `project-brain/rag-provenance`: the knowledge-base scenario names the one collection.

## Impact

- Source: `src/devops_cli/ai/rag/` (`scope.py`, `retriever.py`, `qdrant.py`, `indexer.py`, `ingest.py`, `investigator.py`, `models.py`, `library_store.py`, `drift.py`, `__init__.py`), `src/devops_cli/ai/ai_plans.py`, `src/devops_cli/ai/benchmark/gold_set_scorer.py`, `src/devops_cli/ai/tools/builtin_tools.py`, `src/devops_cli/commands/rag.py`, `src/devops_cli/commands/ai.py`, `src/devops_cli/roadmap/brain_service.py`, `src/devops_cli/research/sweep_judge.py`, `src/devops_cli/github/onboard/service_rows.py`, `src/devops_cli/config/` (constants, defaults, settings), `src/devops_cli/lang/en/` (errors, help, messages) and `src/devops_cli/telemetry/instruments.py`.
- Tests: `tests/ai/rag/`, `tests/commands/`, `tests/security/test_builtin_tools.py`, `tests/roadmap/test_brain_service.py`, `tests/config/`, `tests/support/fakes/qdrant.py` and the MCP tool listing snapshot.
- Documents: the generated references, `ARCHITECTURE.md`, `CONTEXT.md`, `docs/TESTING.md`, `docs/cheatsheets/ai_and_rag.md`, `config.example.yaml`, `k8s/README.md` and the knowledge-base articles `qdrant_client.md` and `rag_context_indexing.md`.
- Users: a search of a private repository from a run that does not belong to it returns public points only. `devops rag query` of a store with no index exits 1 and names the fix. The options and the setting listed above do not exist.
- Metrics: the gauge `devops_cli_rag_points` does not exist. No dashboard or rule reads it.
- Live store: the collections `devops_code` and `devops_docs` leave it after the roll-out.
- No manifest rule and no Secret changes. One comment in `k8s/devops/networkpolicy.yaml` names the command `devops ai rag query`. The Service and the Jobs use the same read-only key.

## One Pull Request

The change fits one pull request. The access filter, the removal of the two-collection code and the typed error touch the same functions (`SemanticRetriever.search`, `QdrantClient.search_points`, `WorkspaceIndexer`) and the same tests, so a split would leave a tree that names two collections or a search with no scope. No group needs a second pull request.

## Feasibility

The premise was confirmed on 2026-12-12 and 2026-12-13.

- **Read-only audit of the live collection** (2026-12-12): 164,297 points, the frozen collections with 86,660 and 164,741 points, and the numbers of problem 3 in Why.
- **Filter placement on a real Qdrant 1.20.3**, in a trial namespace that held a copy of the live collection (164,445 points), with 40 queries of 10 hits for each of 2 task repositories (`.data/agent/scratch/rag-scope/results/filter-matrix-A.json` and `filter-matrix-B.json`). The nested group in both prefetches returned 0 private points of other repositories and 0 points with `internal` or no `visibility`, in 1,600 hits. A prefetch with no filter leaked 81 of 400 hits in A and 60 of 400 in B. A flat `should` on a prefetch and a flat access `should` on the root leaked 195 of 400 hits in A and 191 of 400 in B, which shows the OR merge of qdrant/qdrant#10594. A nested group on the root of the same query returned no hit, as an AND does.
- **Query cost** (`.data/agent/scratch/rag-scope/results/query-cost.json`, 450 timed calls for each shape): the response of the hybrid query fell from a median of 134,872 bytes (limit 50, whole payload) to 7,358 bytes (limit 5, include-list, nested access filter). The server median moved from 6.815 ms to 6.566 ms, which is noise. The nested access filter cost 0.51 ms (6.058 ms with no filter). The names of 9 projects took 2,335.6 ms by scroll and 0.307 ms by facet, with equal counts. A page of 10,000 points cut the stored-state scroll from 148 pages to 15.
- **Source and library**: `qdrant_client.models` has `Filter`, `FieldCondition`, `MatchAny` and `PayloadSelectorInclude`. `NativeQdrantClient.facet` exists in `qdrant-client` 1.20.1. The census of paths that return chunk text is in `design.md` (decision 2): `search_points` has 3 callers and `SemanticRetriever(` has 5 construction sites, and each search reads the scope inside `search`.
- **Pydantic AI**: a sync tool runs in a worker thread with a copy of the context, so a ContextVar that a worker sets reaches the tool. The shipped skill `TOOLS-CORE.md` says to take trusted ids and scope from deps, and not from tool parameters.

The premise holds. No re-scope is needed.

## Existing Tool Considered

- `qdrant-client` 1.20.1 models (`Filter`, `FieldCondition`, `MatchAny`, `PayloadSelectorInclude`) build the filter, and the Qdrant facet API gives the project names. Both are in use. The change adds no dependency.
- Pydantic AI `RunContext` deps and a ContextVar carry the run scope. The task repository comes from `current_repo()`, which the Service and the Jobs already set.
- Open code-index tools were surveyed: CocoIndex, LlamaIndex, Haystack, Chonkie, Semble, ColGREP and the Pydantic AI Harness `SmartSearch`. None gives "public plus task repository" in one server-side dense and BM25 query and also installs on Python 3.15 under a permissive licence. Qdrant itself cannot enforce a payload rule per token since v1.16.0. `design.md` lists the evidence in "Rejected alternatives".
- Cost of building: edits to existing modules and one small module, `scope.py`. The removal of about 110 references costs more tokens than the additions, and the removal is the goal. It saves the cost of keeping two collections in each later change.

The internal code that the change deletes is listed under "Deleted code" in What Changes.
