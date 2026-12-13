# Design

## Decisions

### 1. One collection, one access filter

RAG keeps the one collection `<qdrant.collection_prefix>_rag` (`devops_rag`) with the named vectors `dense` and `bm25`. Public and private repositories stay in it. A search sees public points and the points of the task repository, and nothing else.

The filter is `must[ should[visibility = public, project_name = <task repository>] ]`, with `must_not default_excluded` unless the caller asks for excluded points. The `should` group is nested inside `must`. A flat `should` beside other `must` conditions, or a `should` on the root of a fusion query, is OR-merged with the `should` of a prefetch (qdrant/qdrant#10594), so it can widen the result. The same filter is in every prefetch of the fusion query. The root of the query holds no filter. A point with no `visibility` field, or with another value, matches neither branch and stays hidden. When no task repository is known, the filter has the `visibility = public` branch only.

`project` is a narrowing filter (`must project_name = <project>`). It joins the access filter with AND, so it can never widen access. A search for a private project that is not the task repository returns no point.

Measured facts. A trial namespace held a copy of the live collection (164,445 points) on a real Qdrant 1.20.3. The test ran 40 queries of 10 hits for each of 2 task repositories, A and B, so each shape gave 400 hits for each task repository. A hit that is private and belongs to another repository counts as a leak. A hit with `internal` or no `visibility` from another repository counts as another violation. Result files: `filter-matrix-A.json` and `filter-matrix-B.json`.

| Shape of the filter | Leaks in A | Leaks in B |
| --- | --- | --- |
| Nested group in both prefetches (this design) | 0 of 400 | 0 of 400 |
| The same, with the nested group on the root as well | 0 of 400 | 0 of 400 |
| Nested group in the BM25 prefetch only | 81 of 400 (26 of 40 queries) | 60 of 400 (22 of 40 queries) |
| Flat `should` on another project in a prefetch, flat access `should` on the root | 195 of 400 (34 of 40 queries) | 191 of 400 (25 of 40 queries) |
| The same prefetch, nested access group on the root | 0 hits | 0 hits |

- The nested shape and the same shape with a nested group on the root gave 0 leaks and 0 other violations in 1,600 hits (2 shapes, 2 task repositories, 400 hits each).
- The root filter adds nothing: the hits of the two shapes share 9.9 of 10 ids in A and 9.93 of 10 in B.
- The flat root `should` leaks because Qdrant OR-merges it with the `should` of the prefetch. A nested root group is an AND, so the same prefetch returns no hit at all.
- A prefetch with no filter leaks. Each prefetch must carry the filter.
- Private points of other repositories are 4,794 of 164,445 points in A and 11,165 in B. A root filter alone also gave 0 leaks on this collection. No measured gap separates it from the filter in each prefetch. The filter in each prefetch keeps each candidate list of 100 free of points that the access rule hides, so the fusion never ranks them. This reason is not measured.
- The nested group costs no measurable time. The server median of a hybrid query is 6.058 ms with no filter and 6.566 ms with the nested access filter (`query-cost.json`, shapes `D_hyb_nofilter` and `S3`). The difference is 0.51 ms.

### 2. The task repository comes from the run, never from a caller or a model

`devops_cli.ai.rag.scope.task_repository()` takes no argument. It returns the task repository in the spelling of `service.repos`, which is the spelling that ingest stores in `project_name`. The order is:

1. `current_repo()` of `devops_cli.telemetry.repo_context`, which the workers of the Service and the entry points of a Job set. A ContextVar reaches a sync tool: Pydantic AI runs a sync tool in a worker thread with a copy of the context.
2. The setting `service.github_app.token_repository`, which runner Jobs get as an environment variable. It reaches child processes such as the MCP tools.
3. None. The search then returns public points only.

No caller passes a task repository. `SemanticRetriever.search` and `retrieve_context` take no such argument. The project brain passes `project` and `doc_classes` only. The `repo` of `brain_search` and of `devops brain search --repo` comes from a model, and its default comes from a git origin that the agent can write, so a value from them can never be a source of access. The brain reads the private docs of a repository only in a run whose `current_repo()` is that repository.

No tool schema, MCP option or CLI option names a task repository. `rag_search` has no `project` argument. `devops rag query --project` and the MCP tool `ai_rag_query` give `project` as a narrowing filter. A value in the working copy of a Job, such as a git remote, is never a source, because the agent writes there.

The cache of `investigate_rag_context` holds a result for 60 seconds. Its key holds `task_repository()`, so a result of one scope never answers a lookup of another scope. The cached retriever holds the collection and the settings default only. Each lookup gives its own `top_k`.

Qdrant itself cannot enforce this per credential: the payload claim of an access token was removed in Qdrant 1.16.0, and every Job sends the same read-only key. The filter is the boundary for every code path that returns chunk text. The census of those paths (from `git grep` on the tree):

- `QdrantClient.search_points` has 3 callers: `retriever.py`, `library_store.py` and `research/store.py`. The library store reads `devops_libraries` and the research store reads `devops_research`. Neither collection holds repository content.
- `SemanticRetriever(` is built at 5 sites: `gold_set_scorer.py`, `investigator.py`, `builtin_tools.py`, `commands/rag.py` and `sweep_judge.py`. The 6 call sites of `search` and `retrieve_context` read the scope inside `search`, so no call site can skip it.
- `scroll_points` has 7 callers. Each reads payload keys of its first points (`embedding_model`, `indexed_at`, `visibility`, `head`, `branch`) and returns no chunk text to a model or to a user. Count, scroll and `set_payload` callers are index and admin code and keep seeing private points.

### 3. One collection argument

One helper, `rag_collection_name(settings) -> str`, names the collection. `RagComponents`, `WorkspaceIndexer` and `SemanticRetriever` take one `collection`, with no default. The code holds no pair of code and docs collections, no `DEFAULT_RAG_DOCS_COLLECTION` and no `if docs != code` branch. The commands `rag index`, `rag query`, `rag clear` and `rag ingest` hold no `--collection` option. The gold-set scorer passes its own collection to the retriever in code. A second collection for a test or a trial uses `qdrant.collection_prefix`.

### 4. Search API

`SemanticRetriever.search(query, *, top_k, project, language, category, file_filter, doc_classes, hybrid, include_excluded)`.

- The signature holds no `collection`, no `score_threshold` and no task repository. The hybrid path never used a score threshold, because a fused RRF score has no absolute meaning, so the setting `ai.rag.score_threshold` and the option `--min-score` do not exist.
- `doc_classes` is a server-side `MatchAny` filter on `doc_class`. The project brain passes its allowed classes, so Qdrant ranks only allowed documents and the brain drops no hit after the search.
- The hybrid fetch limit equals `k`. `with_payload` is an include-list of the fields that the result reader uses (`CONST_RAG_RESULT_PAYLOAD_FIELDS`). The prefetch limit stays 100 and the RRF `k` stays 61 (`CONST_RAG_PREFETCH_LIMIT`, `CONST_RAG_RRF_K`).
- `SearchResult` holds `chunk` and `score`. The context block prints `score` only.

The filter language of `QdrantClient` has two keys: `any_of` (a list of equality mappings joined by OR, nested in `must`) and `match_any` (a field to a list of values). An empty `any_of` or `match_any` raises `ValidationError`, so no empty alternative reaches Qdrant. The Qdrant fake in `tests/support/fakes/qdrant.py` implements both with the same semantics.

Measured facts (`query-cost.json`, in-cluster client, 30 queries, 450 timed calls for each shape, 5 results for the reduced shapes):

| Shape | Response median | Server median |
| --- | --- | --- |
| Limit 50, whole payload, `project` filter (S0) | 134,872 bytes | 6.815 ms |
| Limit 5, include-list, nested access filter in both prefetches (S3) | 7,358 bytes | 6.566 ms |

- The response is 94.5 percent smaller. The server time differs by 0.25 ms (3.8 percent), which is noise. The gain is in the bytes that cross the network, not in the search.
- On the live collection with the read-only key (80 calls for each shape), the wall median is 78.25 ms for S0 and 64.757 ms for S3. The server median is 11.767 ms and 10.722 ms.
- The nested access filter adds 0.51 ms at the median (see decision 1).

### 5. Typed errors, no silent empties

`search_points` raises `QdrantCollectionNotFoundError` when Qdrant answers HTTP 404. The decision rests on the status code and not on the text of the answer: a 400, 401, 403 or 500 answer that says "Not found" is a plain `QdrantClientError`. A search on an empty collection returns `[]`. The search path of the retriever catches no exception. Each caller of a search decides what an unavailable index means:

- `rag_search` returns a distinct message ("RAG index unavailable: run devops ai rag index"), never "No semantic matches".
- The project brain reports `answered = False`, as it does for other failures, and the search falls back to the checkout.
- `devops rag query` exits 1 with the error and the fix.
- The investigator does not cache the lookup of a missing index, tries it again at the next lookup, and warns once with the fix.
- The library search (`LibraryVectorStore.search`, collection `devops_libraries`) and the research search (`ResearchStore.search_pages`, collection `devops_research`) call the same `search_points`. A missing collection raises `QdrantCollectionNotFoundError` for both. The library search has one caller, `devops ai ingest query-library`, which exits 1 and names `devops ai ingest library`. The research search has one caller, `ResearchAsk` in `roadmap/ask_tools.py`, which degrades on `QdrantClientError` (`_DEGRADABLE_ERRORS`) as it degrades on a refused key.

The message of the error names both fixes: `devops ai rag index` for the code index and `devops ai ingest library` for the library index.

`count_points`, `scroll_points`, `scroll_payloads` and `facet` keep returning an empty result for a missing collection, because the index state code reads them before the first index run.

### 6. Index cost

`QdrantClient.facet(name, key, *, filter_payload, limit)` wraps the Qdrant facet API (keyword index required; `project_name` and `file_path` have one). `list_project_names` uses it. The stored-state scroll uses a page of 10,000 points with payload keys only.

Measured facts (`query-cost.json`, 164,445 points, 9 projects):

- The scroll of all points for the names took 165 pages, 15,780,603 bytes and 2,335.6 ms (median of 5 runs, in-cluster), and 6,776.4 ms through a port-forward. The approximate facet took 477 bytes, 0.307 ms wall and 0.048 ms server time in-cluster, and 16.778 ms through the port-forward. The 9 names and their counts equal the result of the scroll. The exact facet took 26.953 ms in-cluster, which the names do not need.
- The stored-state scroll reads 147,062 points. A page of 1,000 took 148 pages, 2,137.2 ms in-cluster and 7,981.6 ms through the port-forward. A page of 10,000 took 15 pages, 1,967.7 ms and 3,583.6 ms.

### 7. Code and data that this change deletes

The change deletes the alias cutover (`switch_rag_alias`, `update_alias`, `DEFAULT_RAG_ALIAS_*`), the `reranker.py` stub, `IndexStats` and `get_stats`, the `kb_sync` module with its cooldown constant and its gauge `devops_cli_rag_points`, `knowledge_base_digest`, `load_kb_article`, the underscore aliases of `ingest.py`, the duplicate keys of the `index_workspace` result, the lazy facade of `ai/rag/__init__.py`, the unread help and message strings, the fields `rank_factors`, `rerank_score` and `fused_score` of `SearchResult`, and the `LibraryVectorStore` duck-typing for test doubles. `index_workspace` returns `indexed_files`, `total_chunks`, `removed_files` and `skipped_files`.

The live store holds the frozen collections `devops_code` and `devops_docs`. They are deleted after the merge, the roll-out and a check that `devops_rag` holds every configured repository (a data step in `tasks.md`).

### 8. Visibility of written points

`devops rag index <path>` writes to the one collection under the bare project name. When the path is a git checkout with a GitHub origin, it takes the visibility from `read_repo_visibility`, and a failed read gives `private`. A path with no GitHub origin has no repository to ask and keeps `public`.

`update_points_visibility` and `write_project_state` raise `QdrantClientError` on a failed write. `write_project_state` sets the visibility of the points that the pass did not change. Points that keep the label `public` stay visible to every task, so the pass of that repository fails and the next pass tries again. A failed Qdrant write that has a transient cause (a cut connection, or an answer 429, 502, 503 or 504 after the retries) makes the pass exit 75. Any other Qdrant failure exits 1.

### 9. Known limit

A repository that turns private keeps `visibility = public` on its points until the next ingest pass (a pass runs every 3 minutes). No layout closes this window. A longer cache of the visibility read would stretch it, so the visibility read stays in every pass.

## Rejected alternatives

- **A collection for each repository.** Rejected by ADR 0022 (`docs/adr/0022-one-repository-reference-names-the-objects-labels-and-keys-of-each-repository.md`, section "Considered Options"). Qdrant says "Creating a separate collection for each tenant is rarely the most efficient approach" (<https://qdrant.tech/documentation/manage-data/multitenancy/>). One query reads one collection, so a search over many repositories needs a client-side merge of ranked lists, and #8383 removed that merge from `retriever.py`. The index `project_name` with `is_tenant: true` already exists (`CONST_RAG_PAYLOAD_INDEXES`).
- **One public collection and one collection for each private repository.** A visibility flip would copy points between collections. Qdrant has no copy or move API for points (`init_from` was removed in 1.16.0), so each flip is a scroll, an upsert and a delete, with partial states that can leave private points in the public collection. A flip today is one `set_payload` call (`ingest.py:update_points_visibility`). Qdrant cannot enforce a payload rule per token since 1.16.0 (<https://github.com/qdrant/qdrant/releases/tag/v1.16.0>), and every Job sends one shared read-only key, so the split gives no server-side boundary either.
- **A flat `should` group with a filter on the root of the fusion query.** The trial leaks: a prefetch with a flat `should` and a flat access `should` on the root returned 195 private points of other repositories in 400 hits in A and 191 in B (`filter-matrix-A.json`, `filter-matrix-B.json`, variant V13). The nested form returned 0 (variant V14 and variant V1).
- **A filter in one prefetch only.** The dense prefetch with no filter leaked 81 of 400 hits in A and 60 of 400 in B (variant V6).
- **A lower prefetch limit.** A limit of 30 or 50 cut the server median to 3.238 ms and 4.201 ms (50.7 and 36.0 percent below S3) and changed the top 5: the overlap with the limit-100 result was 0.953 and 0.973 (`query-cost.json`, shapes `S5_pl30` and `S5_pl50`). The loss of recall cannot be judged without the eval set, which #5496 builds. The limit stays 100.
- **A dense-only search for speed.** The server median fell to 1.399 ms (shape `S7`), and the top 5 overlapped the hybrid top 5 by 0.567. Exact identifiers are the reason for the BM25 prefetch, so the search stays hybrid.
- **A cache of the visibility read for 6 hours (#9224).** It stretches the window of section 9 from 3 minutes to 6 hours.
- **Pydantic AI Harness `SmartSearch` for this search.** It lists files with ripgrep, ranks snippets with BM25 and asks a judge model about each one. It searches only the run workspace and sends snippets to the judge provider (installed `pydantic_ai_harness` 0.80.0, `smart_search/_toolset.py`). It cannot read the shared index or apply the access rule. Harness 0.80.0 has no retrieval capability over a vector store.
- **A third-party code index (CocoIndex, LlamaIndex, Haystack, Chonkie, Semble, ColGREP).** None gives "public plus task repository" in one server-side dense and BM25 query and installs on Python 3.15 under a permissive licence. LlamaIndex fuses on the client and Haystack fixes the vector names. Semble requires `tree-sitter>=0.25,<0.27` while this project pins 0.27.0.
- **The alias cutover of #8981.** Qdrant cannot create an alias that has the name of an existing collection (`apply_alias_actions` in `collection_meta_ops.rs`), and `devops_rag` is a real collection. Nothing calls `switch_rag_alias`, and nothing produces its `ndcg_at_10` input.
- **A model-chosen `project` in the tool schema with a check after the search.** A filter after the search drops private hits after Qdrant ranked them, and a check that the model can influence is not a boundary (Pydantic AI skill `TOOLS-CORE.md`: "Take Trusted Ids and Scope From Deps, Not Tool Parameters").
- **A task repository argument for trusted callers, such as the project brain.** The brain takes `repo` from `brain_search`, which a model calls, and from `devops brain search --repo`, so a trusted-looking caller can pass a value that a model chose. Qdrant keeps a hit only when the run names the repository (`tests/roadmap/test_brain_service.py`, `test_search_brain_takes_no_task_repository_from_its_repo_argument`).
