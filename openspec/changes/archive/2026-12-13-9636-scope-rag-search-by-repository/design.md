# Design

## Decisions

### 1. One collection, one access filter

RAG keeps the one collection `<qdrant.collection_prefix>_rag` (`devops_rag`) with the named vectors `dense` and `bm25`. Public and private repositories stay in it. A search sees public points and the points of the task repository, and nothing else.

The filter is `must[ should[visibility = public, project_name = <task repository>] ]`, with `must_not default_excluded` unless the caller asks for excluded points. The `should` group is nested inside `must`. Qdrant merges the root filter of a fusion query with the filter of each prefetch. It concatenates the two `should` lists, so two flat `should` groups join by OR (qdrant/qdrant#10594, closed as not planned). A `must` and a `must_not` merge by AND, and so does a `should` group nested inside `must`. The same filter is in every prefetch of the fusion query. The root of the query holds no filter. A point with no `visibility` field, or with another value, matches neither branch and stays hidden. When no task repository is known, the filter has the `visibility = public` branch only.

`project` is a narrowing filter (`must project_name = <project>`). It joins the access filter with AND, so it can never widen access. A search for a private project that is not the task repository returns no point.

Measured facts. A scratch Qdrant 1.20.3 held a copy of the live collection (164,445 points) on 2026-12-13. The test ran 40 queries of 10 hits for each of 2 task repositories, A and B, so each shape gave 400 hits for each task repository. A hit that is private and belongs to another repository counts as a leak. A hit with `internal` or no `visibility` from another repository counts as another violation.

| Shape of the filter | Leaks in A | Leaks in B |
| --- | --- | --- |
| Nested group in both prefetches (this design) | 0 of 400 | 0 of 400 |
| The same, with the nested group on the root as well | 0 of 400 | 0 of 400 |
| Nested group in the BM25 prefetch only | 81 of 400 (26 of 40 queries) | 60 of 400 (22 of 40 queries) |
| Flat `should` on another project in a prefetch, flat access `should` on the root | 195 of 400 (34 of 40 queries) | 191 of 400 (25 of 40 queries) |
| The same prefetch, nested access filter on the root | 0 hits | 0 hits |

- The nested shape and the same shape with a nested group on the root gave 0 leaks and 0 other violations. That makes 1,600 hits: 2 shapes, 2 task repositories, 400 hits each.
- The root filter adds nothing: the hits of the two shapes share 9.9 of 10 ids in A and 9.93 of 10 in B.
- The flat root `should` leaks because Qdrant concatenates it with the `should` list of the prefetch, so the two groups join by OR. A nested root group is an AND, so the same prefetch returns no hit at all.
- A prefetch with no filter leaks. Each prefetch must carry the filter.
- Private points of other repositories are 4,794 of 164,445 points in A and 11,165 in B. A root filter alone also gave 0 leaks on this collection. No measured gap separates it from the filter in each prefetch. The filter in each prefetch keeps each candidate list of 100 free of points that the access rule hides, so the fusion never ranks them. This reason is not measured.
- The nested group costs no measurable time. The server median of a hybrid query is 6.058 ms with no filter and 6.566 ms with the nested access filter (450 timed calls for each shape). The difference is 0.51 ms.

### 2. The task repository comes from the run, never from a caller or a model

`devops_cli.ai.rag.scope.task_repository()` takes no argument. It returns the task repository in the spelling of `service.repos`, which is the spelling that ingest stores in `project_name`. The order is:

1. `current_repo()` of `devops_cli.telemetry.repo_context`, which the workers of the Service and the entry points of a Job set. A ContextVar reaches a sync tool: Pydantic AI runs a sync tool in a worker thread with a copy of the context.
2. The setting `service.github_app.token_repository`. The settings loader reads it from the environment variable and from the config files of the process.
3. None. The search then returns public points only.

The place of the process decides which files the settings loader reads:

- In a cluster Job, the setting comes from the pinned config file and from the environment variable that the Service sets. The variable `DEVOPS_CLI_CONFIG` pins the file, and the admission policy enforces it on runner Jobs. A pinned file ends the search for a project config, so a file in the working copy of a Job is never read.
- An unpinned local run also reads the project config of its working directory. There the person who runs the command owns the key and the repositories, so the file gives no access that the person does not hold.
- A runner Job holds no Qdrant key, so it runs no RAG search. The `mcp-server` holds the read-only key and sets no task repository, so it reads public points only. A process needs a Qdrant key for `devops_rag` to read any point. The Service worker and a workstation are the two places where a task repository applies.

No caller passes a task repository. `SemanticRetriever.search` and `retrieve_context` take no such argument. The project brain passes `project` and `doc_classes` only. The `repo` of `brain_search` and of `devops brain search --repo` comes from a model. Its default comes from a git origin that the agent can write. So a value from them can never be a source of access. The brain reads the private docs of a repository only in a run whose `current_repo()` is that repository.

No tool schema, MCP option or CLI option names a task repository. `rag_search` has no `project` argument. `devops ai rag query --project` and the MCP tool `ai_rag_query` give `project` as a narrowing filter. A git remote in the working copy is never a source, because the agent writes there. The issue lists an explicit argument as the first source. This design drops it. No caller needs it, and a value that a model chooses is never a source.

The cache of `investigate_rag_context` holds a result for 60 seconds. Its key holds `task_repository()`, so a result of one scope never answers a lookup of another scope. The cached retriever holds the collection and the settings default only. Each lookup gives its own `top_k`.

Qdrant itself cannot enforce this per credential. Qdrant 1.16.0 removed the payload claim of an access token, and every Job sends the same read-only key. The filter is the boundary for every code path that returns chunk text. The census of those paths (from `git grep` on the tree):

- `QdrantClient.search_points` has 3 callers: `retriever.py`, `library_store.py` and `research/store.py`. The library store reads `devops_libraries` and the research store reads `devops_research`. Neither collection holds repository content.
- `SemanticRetriever(` is built at 5 sites: `gold_set_scorer.py`, `investigator.py`, `builtin_tools.py`, `commands/rag.py` and `sweep_judge.py`. The 6 call sites of `search` and `retrieve_context` read the scope inside `search`, so no call site can skip it.
- `scroll_points` has 7 callers. Each reads payload keys of its first points (`embedding_model`, `indexed_at`, `visibility`, `head`, `branch`) and returns no chunk text to a model or to a user. Count, scroll and `set_payload` callers are index and admin code and keep seeing private points.

### 3. One collection argument

One helper, `rag_collection_name(settings) -> str`, names the collection. `RagComponents`, `WorkspaceIndexer` and `SemanticRetriever` take one `collection`, with no default. The code holds no pair of code and docs collections, no `DEFAULT_RAG_DOCS_COLLECTION` and no `if docs != code` branch. The commands `devops ai rag index`, `devops ai rag query`, `devops ai rag clear` and `devops ai rag ingest` hold no `--collection` option. The gold-set scorer passes its own collection to the retriever in code. A second collection for a test or a trial uses `qdrant.collection_prefix`.

### 4. Search API

`SemanticRetriever.search(query, *, top_k, project, language, category, file_filter, doc_classes, hybrid, include_excluded)`.

- The signature holds no `collection`, no `score_threshold` and no task repository. The hybrid path never used a score threshold, because a fused RRF score has no absolute meaning, so the setting `ai.rag.score_threshold` and the option `--min-score` do not exist.
- `doc_classes` is a server-side `MatchAny` filter on `doc_class`. The project brain passes its allowed classes, so Qdrant ranks only allowed documents and the brain drops no hit after the search.
- The hybrid fetch limit equals `k`. `with_payload` is an include-list of the fields that the result reader uses (`CONST_RAG_RESULT_PAYLOAD_FIELDS`). The prefetch limit stays 100 and the RRF `k` stays 61 (`CONST_RAG_PREFETCH_LIMIT`, `CONST_RAG_RRF_K`).
- `SearchResult` holds `chunk` and `score`. The context block prints `score` only.

The filter language of `QdrantClient` has two keys: `any_of` (a list of equality mappings joined by OR, nested in `must`) and `match_any` (a field to a list of values). An `any_of`, a `match_any`, a `must_not` or a `must_range` of the wrong shape raises `ValidationError`. Examples are an empty list, a mapping instead of a list, a bare text instead of a list of values, and a list instead of a mapping. A `must_range` needs a mapping of each field to a mapping with one or more of the bounds `gt`, `gte`, `lt` and `lte`. A range that the filter dropped would let each expired point in. So no malformed condition reaches Qdrant, and none reads as no condition. The only callers of `must_range` are in `ai/research/store.py`. They send `{"expiry": {"gt": <time>}}`, which stays valid. The Qdrant fake in `tests/support/fakes/qdrant.py` implements the four keys with the same semantics. Each method of the fake that takes a filter first calls the real `build_payload_filter`. So the fake keeps no shape rule of its own, and it refuses a wrong shape as the client does.

Measured facts. The in-cluster client sent 30 queries to a copy of the live collection in a scratch Qdrant 1.20.3 on 2026-12-13. Each shape had 450 timed calls. The reduced shapes ask for 5 results.

| Shape | Response median | Server median |
| --- | --- | --- |
| Limit 50, whole payload, `project` filter | 134,872 bytes | 6.815 ms |
| Limit 5, whole payload, `project` filter | 10,531 bytes | 6.971 ms |
| Limit 5, include-list, `project` filter | 7,359 bytes | 6.749 ms |
| Limit 5, include-list, nested access filter in both prefetches | 7,358 bytes | 6.566 ms |

- The response is 94.5 percent smaller. The limit `k` instead of 50 gives 92.2 points of that saving, and the include-list gives 2.3 points.
- The include-list alone cuts the bytes by 14 to 30 percent at limit 5, because `content` dominates the payload. A repeat run gave 7,965 bytes against 9,358 bytes, and a server median about 1 ms higher with the include-list. That difference is noise.
- The server time of the first and the last row differs by 0.25 ms (3.8 percent of the last row), which is noise. The gain is in the bytes that cross the network, not in the search.
- On the live collection with the read-only key, each shape had 80 calls. The wall median is 78.25 ms for the first row and 64.757 ms for the last row. The server median is 11.767 ms and 10.722 ms.
- The nested access filter adds 0.51 ms at the median (see decision 1).

### 5. Typed errors, no silent empties

`search_points` raises `QdrantCollectionNotFoundError` when Qdrant answers HTTP 404. The decision rests on the status code and not on the text of the answer: a 400, 401, 403 or 500 answer that says "Not found" is a plain `QdrantClientError`. The message says that Qdrant answered 404 for the collection, and that the collection does not exist or the Qdrant address is wrong. It names the fixes in one fixed text (see below). A search on an empty collection returns `[]`. The search path of the retriever catches no exception. Each caller of a search decides what an unavailable index means:

- `rag_search` returns a distinct message ("RAG index unavailable: run devops ai rag index"), never "No semantic matches".
- The project brain reports `answered = False`, as it does for other failures, and the search falls back to the checkout.
- `devops ai rag query` exits 1 with the error and the fix.
- The investigator does not count a missing index toward the failures of its breaker. It remembers the missing index for the pause time of the breaker, so a lookup in that time sends no request. It warns once for each process of a missing index, and the warning keeps the whole text of the error, with the fixes. A failed lookup of another kind has its own warning, once for each process. So the first failure of one kind never hides the warning of the other kind, in either order. A lookup after the pause time asks the store again.
- The sweep judge (`research/sweep_judge.py`) searches the index through `_default_rag_search`. It logs a failed RAG search at the warning level and answers no hit, because the judge can answer that the corpus does not settle a question.
- The library search (`LibraryVectorStore.search`, collection `devops_libraries`) and the research search (`ResearchStore.search_pages`, collection `devops_research`) call the same `search_points`. A missing collection raises `QdrantCollectionNotFoundError` for both. The library search has one caller, `devops ai ingest query-library`, which exits 1 and names `devops ai ingest index-libraries`. The research search has one caller, `ResearchAsk` in `roadmap/ask_tools.py`, which degrades on `QdrantClientError` (`_DEGRADABLE_ERRORS`) as it degrades on a refused key.

The message states what is known: Qdrant answered 404, and the collection does not exist or the address is wrong. It then names the fix of each kind of index, `devops ai rag index` for the RAG index and `devops ai ingest index-libraries` for the library index, and the setting `qdrant.url` for the address. One text serves every collection, because a 404 can come from a wrong address.

The check of the embedding model of a search keeps its result only when the collection records a model. A search of a missing or empty collection leaves the cache as it was. So a later search of the built index finds a model that differs from the configured model.

`count_points`, `scroll_points`, `scroll_payloads` and `facet` keep returning an empty result for a missing collection, because the index state code reads them before the first index run. `facet` and the scroll reads decide on the HTTP 404 status, as `search_points` does. A scroll that fails with another status raises `QdrantClientError`, whatever its text says. The local mode of the client has no HTTP status. It raises a `ValueError` with the words "not found", so a scroll accepts an error of exactly that class, and no other class by its words.

### 6. Index cost

`QdrantClient.facet(name, key, *, filter_payload, limit)` wraps the Qdrant facet API (keyword index required; `project_name` and `file_path` have one). `list_project_names` uses it with an explicit limit of 10,000 names, and logs a warning when the facet returns as many names as the limit. The stored-state scroll uses a page of 10,000 points with payload keys only.

Measured facts (164,445 points, 9 projects, on a copy of the live collection in a scratch Qdrant 1.20.3 on 2026-12-13):

- The scroll of all points for the names took 165 pages, 15,780,603 bytes and 2,335.6 ms (median of 5 runs, in-cluster). Through a port-forward it took 6,776.4 ms.
- The approximate facet took 477 bytes, 0.307 ms wall and 0.048 ms server time in-cluster. Through the port-forward it took 16.778 ms. The 9 names and their counts equal the result of the scroll. The exact facet took 26.953 ms in-cluster, which the names do not need.
- The stored-state scroll reads 147,062 points. A page of 1,000 took 148 pages, 2,137.2 ms in-cluster and 7,981.6 ms through the port-forward. A page of 10,000 took 15 pages, 1,967.7 ms and 3,583.6 ms.

### 7. Code and data that this change deletes

The change deletes these items:

- the alias cutover (`switch_rag_alias`, `update_alias`, `DEFAULT_RAG_ALIAS_*`)
- the `reranker.py` stub, `IndexStats` and `get_stats`
- the `kb_sync` module with its cooldown constant and its gauge `devops_cli_rag_points`
- `knowledge_base_digest` and `load_kb_article`
- the underscore aliases of `ingest.py`, and the duplicate keys of the `index_workspace` result
- the lazy facade of `ai/rag/__init__.py`, and the unread help and message strings
- the fields `rank_factors`, `rerank_score` and `fused_score` of `SearchResult`
- the `LibraryVectorStore` duck-typing for test doubles

`index_workspace` returns `indexed_files`, `total_chunks`, `removed_files` and `skipped_files`.

The live store holds the frozen collections `devops_code` and `devops_docs`. They are deleted after the merge, the roll-out and a check that `devops_rag` holds every configured repository (a data step in `tasks.md`).

### 8. Visibility of written points

`devops ai rag index <path>` writes to the one collection under the bare project name. It reads the visibility from GitHub with `read_repo_visibility` only when the origin is on a GitHub host, and a failed read gives `private`. A failed git call inside a path that holds a `.git` entry gives `private`. A path with no `.git` entry, a checkout with no origin and a checkout with a foreign origin have no GitHub repository to ask and keep `public`. A `private` stamp on a project name with no slash prints a warning that names the project, because no task repository has that name, so no search reads those points. The project is the value of `--project`, or the name of the indexed folder. The indexer gives the points that name.

The host decides whether an origin is on GitHub. A host is on GitHub when it is one of `CONST_GITHUB_HOSTS`: `github.com`, `www.github.com` and `ssh.github.com`. The command compares the host in lower case, with one trailing dot removed, so `GitHub.com.` is on GitHub. A host that only holds the name, such as `github.com.example.com`, or a user part such as `github.com@example.com`, is foreign.

An origin in SSH form (scp-style, or a URL scheme that holds `ssh`) can name an alias of the SSH configuration of the user. An example is `git@gh-work:owner/name.git` with a `Host gh-work` block that sets `HostName github.com`. A list of hosts cannot know such an alias. So for an origin in SSH form with a host that is not on GitHub, the command runs `ssh -G -- <host>` and reads the `hostname` line. `ssh -G` is an OpenSSH option. It prints the settings that `ssh` would use, reads the SSH configuration of the user, and opens no connection. A GitHub host asks GitHub for `owner/name`. Another host is foreign, so the points stay `public` and GitHub gets no question. A web, git or path origin has no alias. Its host is foreign at once when it is not on GitHub, and `ssh` does not run.

When `ssh -G` cannot answer, the host is not known. The points are `private`, GitHub gets no question, and a warning names the cause. The causes are a status other than 0 (a missing `ssh` gives status 127), a run longer than 5 seconds (`CONST_SSH_RESOLVE_TIMEOUT_SECONDS`) and an output with no `hostname` line. The answer fails closed, because an alias could hide a private repository, and a `public` stamp would then show it to every task. A repository sets the host of its origin, so the host is data and not a command. `ssh` runs only for a host that matches `[A-Za-z0-9][A-Za-z0-9._:-]*`, and the host follows `--`. So a host that starts with a dash never becomes an option of `ssh`, such as `-oProxyCommand=...`. A host with a space, a control character or shell syntax never reaches a `Match exec` line of the user. Such a host stores `private` with a warning, and `ssh` does not run.

`QdrantClient.set_payload` raises on every failure: HTTP 404 gives `QdrantCollectionNotFoundError`, decided on the status code, and any other failure gives `QdrantClientError`. `update_points_visibility` and `write_project_state` raise on a failed write. `write_project_state` sets the visibility of the points that the pass did not change. Points that keep the label `public` stay visible to every task, so the pass of that repository fails and the next pass tries again. A failed Qdrant write that has a transient cause (a cut connection, or an answer 429, 502, 503 or 504 after the retries) makes the pass exit 75. Any other Qdrant failure exits 1. A failed read of the GitHub visibility is no Qdrant failure. `read_repo_visibility` gives `private`, so a private repository never reads as public, and the pass goes on.

`read_project_state` raises `QdrantClientError` on a failed read. A missing collection, or a project with no point, gives an empty state. A failed read fails the pass of that repository, and the pass exits 75 when the cause is transient. A failed read must not read as a repository with no recorded visibility, because the pass would then skip the rewrite of a repository that turned private. The drift check reads a failed read as an unknown visibility: it stamps `private` and logs a warning.

### 9. Known limits

- **Visibility window.** A repository that turns private keeps `visibility = public` on its points until a pass reaches the repository. A pass indexes the repositories one after another. It reads the visibility of repository N after it indexed repositories 1 to N-1. Normally the pass reaches the repository within one pass, about 4 minutes. It takes longer after a long reindex of an earlier repository. A retry after exit 75 adds a backoff of 30 seconds, 1 minute and 2 minutes. The active deadline of the workflow, 2 hours, ends a pass. No layout closes this window. A longer cache of the visibility read would stretch it, so the visibility read stays in every pass.
- **Brain index.** `brain_search` reads the shared brain index in Valkey for the `repo` argument that the model names. The entries hold item numbers, verdicts, check times, tool names and URLs, and no chunk text. So every run can read the index metadata of every configured repository, and the chunk text is scoped. This read lies outside the scope of this change. Issue #9678 tracks it.
- **Text rules of the other reads.** `set_payload`, `search_points`, `facet` and the scroll reads (`scroll_points` and `scroll_payloads`) decide a missing collection on the HTTP status. `count_points`, `get_collection_info` and `delete_collection` still read the text of the answer. A count can read 0 for an HTTP 500 with the words "not found". The local mode of the client has no HTTP status and raises a `ValueError` with those words. The scroll reads accept that exact class, and the three other reads need their own decision for that mode. This change leaves these three reads as they are. Issue #9677 tracks them.
- **Tied hits.** The order of tied RRF hits is not stable (qdrant/qdrant#6814). Two identical requests can return different top-k sets when RRF scores tie. A request shape with limit 50 and a cut to `k` has the same noise. Issue #9662 tracks a stable order of tied hits.

## Rejected alternatives

- **A collection for each repository.** Rejected by ADR 0022 (`docs/adr/0022-one-repository-reference-names-the-objects-labels-and-keys-of-each-repository.md`, section "Considered Options"). Qdrant says "Creating a separate collection for each tenant is rarely the most efficient approach" (<https://qdrant.tech/documentation/manage-data/multitenancy/>). One query reads one collection, so a search over many repositories needs a client-side merge of ranked lists, and #8383 removed that merge from `retriever.py`. The index `project_name` with `is_tenant: true` already exists (`CONST_RAG_PAYLOAD_INDEXES`).
- **One public collection and one collection for each private repository.** A visibility flip would copy points between collections. Qdrant has no copy or move API for points (Qdrant 1.16.0 removed `init_from`). So each flip is a scroll, an upsert and a delete, with partial states that can leave private points in the public collection. A flip in one collection is one `set_payload` call (`ingest.py:update_points_visibility`). Qdrant cannot enforce a payload rule per token since 1.16.0 (<https://github.com/qdrant/qdrant/releases/tag/v1.16.0>). Every Job sends one shared read-only key, so the split gives no server-side boundary either.
- **A flat `should` group with a filter on the root of the fusion query.** The trial leaks. A prefetch with a flat `should` and a flat access `should` on the root returned 195 private points of other repositories in 400 hits in A and 191 in B. The nested form returned 0.
- **A filter in one prefetch only.** The dense prefetch with no filter leaked 81 of 400 hits in A and 60 of 400 in B.
- **A lower prefetch limit.** A prefetch limit of 30 or 50 cut the server median to 3.238 ms and 4.201 ms (50.7 and 36.0 percent below the shape with limit 100). The top-5 overlap with the limit-100 result was 0.953 and 0.973. Those overlaps sit in the noise floor of tied RRF scores. Two identical requests return a different top-5 set for 6 of 30 queries (see decision 9). So the overlap proves no loss of recall. The eval set that #5496 builds can judge the loss. The limit stays 100.
- **A dense-only search for speed.** The server median fell to 1.399 ms, and the top 5 overlapped the hybrid top 5 by 0.567. Exact identifiers are the reason for the BM25 prefetch, so the search stays hybrid.
- **A hand-written parser of the SSH configuration.** It would have to copy the `Include`, `Match` and token rules of OpenSSH. `ssh -G` already applies them, so the command asks `ssh -G` and parses one line of its output.
- **A `public` stamp when `ssh -G` cannot answer.** A repository that hides behind an alias would read as public, and every task would see its points. The command stores `private` and warns, because a wrong `private` stamp costs a hidden search result and a wrong `public` stamp leaks a private repository.
- **A cache of the visibility read for 6 hours (#9224).** It stretches the window of section 9 from about one pass to 6 hours.
- **Pydantic AI Harness `SmartSearch` for this search.** It lists files with ripgrep, ranks snippets with BM25 and asks a judge model about each one. It searches only the run workspace and sends snippets to the judge provider (installed `pydantic_ai_harness` 0.80.0, `smart_search/_toolset.py`). It cannot read the shared index or apply the access rule. Harness 0.80.0 has no retrieval capability over a vector store.
- **A third-party code index (CocoIndex, LlamaIndex, Haystack, Chonkie, Semble, ColGREP).** None gives "public plus task repository" in one server-side dense and BM25 query and installs on Python 3.15 under a permissive licence. LlamaIndex fuses on the client and Haystack fixes the vector names. Semble requires `tree-sitter>=0.25,<0.27` while this project pins 0.27.0.
- **The alias cutover of #8981.** Qdrant cannot create an alias that has the name of an existing collection (`apply_alias_actions` in `collection_meta_ops.rs`), and `devops_rag` is a real collection. Nothing calls `switch_rag_alias`, and nothing produces its `ndcg_at_10` input.
- **A model-chosen `project` in the tool schema with a check after the search.** A filter after the search drops private hits after Qdrant ranked them. A check that the model can influence is not a boundary (Pydantic AI skill `TOOLS-CORE.md`: "Take Trusted Ids and Scope From Deps, Not Tool Parameters").
- **A task repository argument for trusted callers, such as the project brain.** The brain takes `repo` from `brain_search`, which a model calls, and from `devops brain search --repo`, so a trusted-looking caller can pass a value that a model chose. Qdrant keeps a hit only when the run names the repository (`tests/roadmap/test_brain_service.py`, `test_search_brain_takes_no_task_repository_from_its_repo_argument`).
