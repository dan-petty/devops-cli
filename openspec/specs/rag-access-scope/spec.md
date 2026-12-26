# rag-access-scope Specification

## Purpose

A RAG search reads one Qdrant collection. It sees the public points and the points of its task repository, and nothing else. This capability holds the access filter and the source of the task repository. It holds the typed error for a collection that does not exist, and the query shape that keeps a search small.

## Requirements

### Requirement: A search sees the public points and the points of the task repository

`SemanticRetriever.search` and `SemanticRetriever.retrieve_context` SHALL return a point only when its `visibility` is `public` or its `project_name` is the task repository of the run. A point with no `visibility`, or with another value such as `internal`, SHALL stay hidden unless its `project_name` is the task repository. A search with no task repository SHALL return public points only. The rule SHALL hold for each ranking and for the fusion of them.

#### Scenario: No task repository

- **WHEN** the collection holds a public point and a private point of `org/a` and of `org/b`, and a search runs outside any run scope
- **THEN** the search returns the two public points and no private point

#### Scenario: A task repository

- **WHEN** a search of the same collection runs in the run scope of `org/a`
- **THEN** the search returns the public points of both projects and the private point of `org/a`, and returns no private point of `org/b`

#### Scenario: A point that only one ranking finds

- **WHEN** one private point of `org/b` matches the query term but not the vector, another matches the vector but not the term, and the run scope is `org/a`
- **THEN** the search returns neither point

#### Scenario: A point with no visibility or an internal one

- **WHEN** `org/b` holds a point with no `visibility` and a point with `visibility` `internal`
- **THEN** a search in the run scope of `org/a` returns neither point, and a search in the run scope of `org/b` returns both

#### Scenario: A dense-only search

- **WHEN** a search runs with `hybrid=False` in the run scope of `org/a`
- **THEN** it returns the public points of both projects and the private point of `org/a`, and no private point of `org/b`

### Requirement: The access filter sits inside must in each query of a search
The filter of a search SHALL hold the access rule as one `should` group inside `must`: `visibility = public`, and `project_name = <task repository>` when the run has one. The narrowing conditions of the search SHALL sit beside that group in the same `must`. A dense-only query SHALL send the filter as its query filter.

#### Scenario: A dense-only query
- **WHEN** `search_points` runs with no `query_text` and the filter `any_of` of `visibility = public`
- **THEN** the body holds no `prefetch`, and its `filter` is `must` of one `should` group with the public condition

### Requirement: The fusion query sends the access filter in each prefetch

The fusion query SHALL send the same filter in each of its prefetches: the dense prefetch, the lexical text prefetch, and the identifier text prefetch when the query holds a code identifier. Its root SHALL hold no `should`. Qdrant concatenates the `should` list of the root filter with the `should` list of a prefetch filter, so two flat `should` groups join by OR (qdrant/qdrant#10594). The access filter SHALL stay nested inside `must`, where it joins the other conditions by AND.

#### Scenario: The fusion query

- **WHEN** `QdrantClient.search_points` runs a hybrid search against `serving_qdrant()` with the filter `any_of` of `visibility = public` and `project_name = org/a`, `language = go` and `must_not` of `default_excluded`
- **THEN** each prefetch of the `POST /collections/devops_rag/points/query` body holds `must` of one `should` group with the two access conditions and the `language` condition, and `must_not` of `default_excluded`
- **AND** the root of the body holds no `should`

#### Scenario: A fusion query with an identifier

- **WHEN** `QdrantClient.search_points` runs a hybrid search with `query_text` `exact_identifier` and the same filter
- **THEN** each of the three prefetches holds the access filter, and the root holds no `should`

#### Scenario: The retriever over the real client

- **WHEN** a `SemanticRetriever` over the real client searches with `project` `org/a` and `language` `python` in the run scope of `org/a`
- **THEN** each prefetch filter equals `must` of the access filter, the `project_name` condition and the `language` condition, with `must_not` of `default_excluded`

### Requirement: The Qdrant client filter holds an alternative group
`QdrantClient` SHALL read the key `any_of` of a payload filter as a list of mappings joined by OR and nested in `must`. A mapping with two fields SHALL need both. Each other key of the filter SHALL join by AND. The Qdrant fake SHALL read the key with the same meaning.

#### Scenario: One of the mappings
- **WHEN** a collection holds a public and a private point of `org/a`, and a public and a private point of `org/b`, and a search gives `any_of` of `visibility = public` and `project_name = org/b`
- **THEN** it finds the two public points and the private point of `org/b`

#### Scenario: The other conditions join by AND
- **WHEN** the same search adds the condition `language = python`
- **THEN** it finds only the points of `org/b` whose language is python

#### Scenario: A point with no visibility
- **WHEN** a point of `org/c` holds no `visibility`, and a search gives `any_of` of `visibility = public`, then `any_of` of `visibility = public` and `project_name = org/c`
- **THEN** the first search hides the point, and the second finds it

#### Scenario: A mapping with two fields
- **WHEN** a search gives `any_of` of the mapping `project_name = org/a` with `visibility = private`, and the mapping `file_path = pub-b`
- **THEN** it finds the private point of `org/a` and the point `pub-b`, and not the public point of `org/a`

### Requirement: The Qdrant client filter holds a value list
`QdrantClient` SHALL read the key `match_any` as a mapping of a field to a list of values, and SHALL join it to the other keys by AND. The Qdrant fake SHALL read the key with the same meaning.

#### Scenario: A value list
- **WHEN** a search gives `match_any` of `doc_class` with the values `hand-written` and `record`
- **THEN** it finds the points of those two classes and no other point

### Requirement: A filter value of the wrong shape raises an error
These filter values SHALL raise `ValidationError` that names the key:

- an `any_of` that is no list of one or more mappings
- a `match_any` that is no mapping of a field to a list of one or more values
- a `must_not` that is no mapping

A value of the wrong shape SHALL NOT read as no condition. A filter that dropped a condition would let each point in.

#### Scenario: An empty alternative
- **WHEN** a search gives `any_of` as an empty list, or `match_any` of `doc_class` with an empty list
- **THEN** the client raises `ValidationError` that names the key and sends no request

#### Scenario: A value of the wrong shape
- **WHEN** a search gives `any_of` as a mapping, `match_any` of `doc_class` as the text `record`, or `must_not` as a list
- **THEN** the client raises `ValidationError` that names the key and sends no request

### Requirement: A range of the wrong shape raises an error
A `must_range` SHALL be a mapping of a payload field to a mapping with one or more of the bounds `gt`, `gte`, `lt` and `lte`. Each other value SHALL raise `ValidationError` that names the key or the field. A range that the filter dropped would let each expired point in.

#### Scenario: A range that is no mapping
- **WHEN** a search gives `must_range` as a text, a list or `None`
- **THEN** the client raises `ValidationError` that names `must_range` and sends no request

#### Scenario: A range with no valid bound
- **WHEN** a search gives `must_range` of `expiry` as a text, a list, an empty mapping, or a mapping whose only key is `gtee`
- **THEN** the client raises `ValidationError` that names `expiry` and sends no request

### Requirement: The Qdrant fake refuses the filter shapes that the client refuses
Each method of the Qdrant fake that takes a filter SHALL call `build_payload_filter` before it reads the collection. So the fake raises the `ValidationError` of the client, also on an empty collection.

#### Scenario: A wrong shape on each method
- **WHEN** a test gives the fake a filter of a wrong shape on `search_points`, `facet`, `count_points`, `scroll_points`, `scroll_payloads` or `set_payload`
- **THEN** the fake raises `ValidationError`, as the client does

### Requirement: The task repository comes from the run
`devops_cli.ai.rag.scope.task_repository()` SHALL return the repository of the first source that names one: `current_repo()` of `devops_cli.telemetry.repo_context`, then the setting `service.github_app.token_repository`. The settings loader reads that setting from the environment variable and from the config files of the process. With no source the function SHALL return None. A git origin SHALL NOT be a source.

#### Scenario: No source
- **WHEN** `service.repos` lists one repository, and no run scope and no `token_repository` is set
- **THEN** `task_repository()` returns None

#### Scenario: The run comes before the Job setting
- **WHEN** the run scope is `example/from-run` and `token_repository` is `example/from-job`
- **THEN** `task_repository()` returns `example/from-run`

#### Scenario: The Job setting is the last source
- **WHEN** no run scope is set and `token_repository` is `example/from-job`
- **THEN** `task_repository()` returns `example/from-job`

#### Scenario: A git origin in the working directory
- **WHEN** the working directory holds a `.git/config` with the origin `https://github.com/example/repo-one.git`, and no run scope and no `token_repository` is set
- **THEN** `task_repository()` returns None

### Requirement: The task repository has the spelling of service.repos
When an entry of `service.repos` equals the name with case ignored, `task_repository()` SHALL return the spelling of that entry, because ingest stores that spelling as `project_name`. A name that no entry matches SHALL keep the spelling that it came with.

#### Scenario: The spelling of service.repos
- **WHEN** `service.repos` lists `Example/Repo-One`, and the run scope is `EXAMPLE/REPO-ONE`, or `token_repository` is `EXAMPLE/repo-ONE`
- **THEN** `task_repository()` returns `Example/Repo-One`

#### Scenario: A repository that service.repos does not list
- **WHEN** the run scope is `Example/Other` and `service.repos` does not list it
- **THEN** `task_repository()` returns `Example/Other`

### Requirement: No argument names the task repository
`task_repository()` SHALL take no argument. `SemanticRetriever.search` and `SemanticRetriever.retrieve_context` SHALL read it at each call and SHALL take no task repository argument. A CLI option, an MCP argument and a tool argument SHALL NOT name it.

#### Scenario: The scope is read at each call
- **WHEN** one retriever searches in the run scope of `example/one`, then in the run scope of `example/two`, then outside any scope
- **THEN** the three searches use the task repositories `example/one`, `example/two` and None

#### Scenario: No argument names the scope
- **WHEN** a test reads the signatures of `task_repository`, `SemanticRetriever.search` and `SemanticRetriever.retrieve_context`
- **THEN** none of them holds a `task_repo` parameter, and `task_repository` holds no parameter

### Requirement: No tool and no caller names the task repository
The `rag_search` agent tool SHALL take `query`, `top_k`, `language` and `category`, and no project. The project brain SHALL pass `project` and `doc_classes` to its docs search, and no task repository. The `repo` of `brain_search` and of `devops brain search --repo` comes from a model or from a git origin that an agent can write. A private chunk SHALL show in a search only when the run names its repository.

#### Scenario: The agent tool in two runs
- **WHEN** the collection holds a public chunk of `owner/open` and a private chunk of `owner/closed`, and `rag_search` runs in the run scope of `owner/other` and then of `owner/closed`
- **THEN** the first reply holds the public chunk and not the private chunk, the second reply holds the private chunk, and `rag_search` has no `project` parameter

#### Scenario: The repository argument of the brain
- **WHEN** a repository holds a private doc and a public doc, and `search_brain` runs for it with no run scope and then in the run scope of another repository
- **THEN** both searches return the public doc only

#### Scenario: The brain in the run of its repository
- **WHEN** a private doc of the repository and a private doc of another repository match the text, and `search_brain` runs in the run scope of the first
- **THEN** a search for the repository returns its private doc, and a search for the other repository returns no doc

### Requirement: A narrowing project never widens access
The `project` of a search SHALL join the access rule by AND as `must project_name = <project>`. A search for a private project that is not the task repository SHALL return no point of that project. `devops ai rag query --project` and the MCP tool `ai_rag_query` SHALL give `project` as this narrowing condition only.

#### Scenario: A private project that is not the task repository
- **WHEN** a search names `project` `org/b`, whose points are public and private, in the run scope of `org/a`
- **THEN** it returns the public points of `org/b` and no private point

#### Scenario: A project with no task repository
- **WHEN** a search names `project` `org/b` outside any run scope
- **THEN** it returns the public points of `org/b` only

#### Scenario: The project is the task repository
- **WHEN** a search names `project` `org/a` in the run scope of `org/a`
- **THEN** it returns the public and the private points of `org/a` and no point of another project

#### Scenario: The command
- **WHEN** a private chunk of `owner/closed` exists, and `devops ai rag query "closed notes" --project owner/closed` runs outside any run scope
- **THEN** the command exits 0 and its output does not name the file of the private chunk

### Requirement: A cached investigation result is never served to another scope
The cache key of `investigate_rag_context` SHALL hold the task repository. So a result for one repository never answers the same query in a run for another repository. It never answers it in a run with no repository.

#### Scenario: One query in three scopes
- **WHEN** the collection holds a public chunk of `owner/open` and a private chunk of `owner/closed`, and one query runs in four scopes
- **AND** the scopes are `owner/closed`, `owner/other`, no scope, and `owner/closed` again
- **THEN** the results are both chunks, the public chunk, the public chunk and both chunks, and the store gets 3 searches

### Requirement: A search of a collection that does not exist raises a typed error
`QdrantClient.search_points` SHALL raise `QdrantCollectionNotFoundError`, a subclass of `QdrantClientError`, when Qdrant answers HTTP 404. The error SHALL hold the collection name. The decision SHALL rest on the HTTP status and not on the text of the answer.

#### Scenario: A missing collection
- **WHEN** `search_points("devops_rag", ...)` runs against `serving_qdrant()` that answers HTTP 404
- **THEN** it raises `QdrantCollectionNotFoundError` whose `collection` is `devops_rag`

#### Scenario: Another status with the same words
- **WHEN** Qdrant answers HTTP 400, 401, 403 or 500 with a body that says "Not found" and "404"
- **THEN** `search_points` raises `QdrantClientError` that names the search of `devops_rag`, and the error is no `QdrantCollectionNotFoundError`

### Requirement: A search that fails never reads as no hit
A search of a collection with no point SHALL return an empty list. `SemanticRetriever.search` SHALL let a failure of Qdrant raise, and SHALL read no failure as no hit. A search that raises SHALL show as an error of the stage `search` on the RAG histogram.

#### Scenario: A collection with no point
- **WHEN** `search_points` runs on a collection that exists and holds no point
- **THEN** it returns an empty list

#### Scenario: The retriever
- **WHEN** a retriever searches a store with no `devops_rag`, and then the same store after `ensure_collection`
- **THEN** the first search raises `QdrantCollectionNotFoundError` with `devops ai rag index` in its message, and the second returns an empty list

#### Scenario: A failed search
- **WHEN** Qdrant fails a `search_points` call of a collection that exists
- **THEN** the retriever raises `QdrantClientError` and returns no empty list

#### Scenario: The histogram
- **WHEN** a retriever searches a store with no `devops_rag`
- **THEN** the RAG histogram holds the stages `embedding` with outcome `ok`, `search` with outcome `error` and `total` with outcome `error`

### Requirement: A model check that found no recorded model is not cached
`SemanticRetriever.search` SHALL keep the result of its check of the embedding model of a collection only when the collection records a model. A search of a collection that does not exist, or that holds no point, SHALL leave the cache as it was. So a later search of the built index finds a model that differs from the configured model.

#### Scenario: A missing index, then an index of another model
- **WHEN** a retriever searches a store with no `devops_rag`, a test builds `devops_rag` with points that record another embedding model than the configured one, and the retriever searches again
- **THEN** the second search raises `EmbeddingsError` that names both models

#### Scenario: A collection with no point, then an index of another model
- **WHEN** a retriever searches an empty `devops_rag`, a test adds points that record another embedding model than the configured one, and the retriever searches again
- **THEN** the second search raises `EmbeddingsError` that names both models

### Requirement: Reads of index state give no value for a collection that does not exist
`count_points`, `scroll_points`, `scroll_payloads` and `facet` of a collection that does not exist SHALL return no value and raise no error. The index state code reads them before the first index run.

#### Scenario: Reads of index state
- **WHEN** `count_points`, `scroll_points` and `scroll_payloads` read a collection that Qdrant answers with HTTP 404
- **THEN** they give 0, an empty list and no payload, and raise no error

### Requirement: A scroll decides a missing collection on the HTTP status
`facet`, `scroll_points` and `scroll_payloads` SHALL decide that a collection does not exist on the HTTP 404 status, and never on the words of the answer. The local mode of the client has no HTTP status. There a scroll SHALL also accept an error of exactly the class `ValueError` with the words "not found". A scroll that fails in another way SHALL raise `QdrantClientError` that names the collection.

#### Scenario: A scroll that fails with another status
- **WHEN** Qdrant answers `scroll_points` or `scroll_payloads` with HTTP 400 or 500 and a body that says "Not found" or "404"
- **THEN** the scroll raises `QdrantClientError` that names the scroll of the collection, and not an empty result

#### Scenario: The local mode
- **WHEN** the local mode of the client raises a `ValueError` with the words "not found" for a scroll of a collection that does not exist
- **THEN** the scroll gives no point, and a `RuntimeError`, a `KeyError` or another `ValueError` with such words raises `QdrantClientError`

### Requirement: The agent tool and the query command report a missing index
`rag_search` SHALL reply "RAG index unavailable: run devops ai rag index" for a store with no RAG collection, and SHALL create no collection. `devops ai rag query` SHALL exit 1 with that message. `rag_search` SHALL read no frozen collection `devops_code` or `devops_docs`.

#### Scenario: The agent tool
- **WHEN** `rag_search` runs on a store that holds no collection
- **THEN** it replies with the unavailable message, which differs from the reply for a search with no hit, and the store still holds no collection

#### Scenario: A frozen collection
- **WHEN** the store holds `devops_code` or `devops_docs` with a matching chunk and no `devops_rag`
- **THEN** `rag_search` replies with the unavailable message and the reply does not hold the path of the chunk

#### Scenario: The query command
- **WHEN** `devops ai rag query run_app` runs on a store that holds no collection
- **THEN** it exits 1, prints the unavailable message, and the store holds no collection

### Requirement: The brain treats a missing index as no answer
The project brain SHALL report its docs source as not answered, so the search falls back to the checkout. The capability `rag-lookup-pause` holds the rule of the investigator for a missing index.

#### Scenario: The project brain
- **WHEN** the docs search of `search_brain` runs on a store with no `devops_rag`
- **THEN** it returns no record and `answered` is false

### Requirement: A search asks for k points
`SemanticRetriever.search` SHALL give Qdrant a limit of `k + 2` in a hybrid search, where `2` is the tie margin `CONST_RAG_RRF_TIE_MARGIN`, and a limit that equals the `k` of the search in a dense-only search, with `k` no more than `CONST_RAG_MAX_TOP_K`. It SHALL give no score threshold in the hybrid and in the dense-only query. `doc_classes` SHALL be a server-side filter on `doc_class`.

#### Scenario: The limit and the fields
- **WHEN** a retriever searches with `top_k` 3, hybrid and then dense-only
- **THEN** the hybrid call of the client holds limit 5 and the dense-only call holds limit 3
- **AND** both calls hold no score threshold and the payload keys of `CONST_RAG_RESULT_PAYLOAD_FIELDS`, and only the first holds the query text

#### Scenario: Document classes
- **WHEN** a collection holds a `hand-written`, a `generated` and a `tool-owned` document, and a search gives `doc_classes` of `hand-written` and `generated`
- **THEN** it returns the first two documents

### Requirement: A search asks for the payload fields that the reader uses
`SemanticRetriever.search` SHALL ask for the payload keys of `CONST_RAG_RESULT_PAYLOAD_FIELDS` only, and that tuple SHALL equal the set of keys that the result projection reads. `QdrantClient.search_points` SHALL ask for the whole payload when its caller names no keys.

#### Scenario: The fields equal the reader
- **WHEN** the result projection reads a payload that records each key that it asks for
- **THEN** the recorded keys equal `CONST_RAG_RESULT_PAYLOAD_FIELDS`

#### Scenario: A list of payload keys
- **WHEN** `search_points` runs with `with_payload` `["file_path", "content"]` against `serving_qdrant()`
- **THEN** the request body holds `with_payload` `{"include": ["file_path", "content"]}`, and the answer holds only those keys

#### Scenario: The whole payload by default
- **WHEN** `search_points` runs with no `with_payload`
- **THEN** the request body holds `with_payload` `true`

### Requirement: A facet request counts the points of each value
`QdrantClient.facet(name, key, *, filter_payload, limit)` SHALL send one `POST /collections/<name>/facet` request with the key, the filter and the limit. It SHALL return the count of the points of each value that match the filter, the value with most points first. A collection that Qdrant answers with HTTP 404 SHALL give an empty mapping. Another failure SHALL raise `QdrantClientError`.

#### Scenario: The counts of a key
- **WHEN** a collection holds 2 points of `org/a`, 2 of `org/b` and 1 of `org/c`, and `facet("scoped", "project_name")` runs
- **THEN** it returns `{"org/a": 2, "org/b": 2, "org/c": 1}`

#### Scenario: A filter and a limit
- **WHEN** `facet` runs with the filter `language = go`, then with `limit` 2
- **THEN** the first call counts only the points whose language is go, and the second returns 2 values

#### Scenario: The request
- **WHEN** `facet("devops_rag", "project_name", filter_payload={"language": "go"}, limit=50)` runs against `serving_qdrant()`
- **THEN** the request is `POST /collections/devops_rag/facet` with `key` `project_name`, `limit` 50 and the filter `language = go`

#### Scenario: A missing collection and a failure
- **WHEN** Qdrant answers a facet request with HTTP 404, and then with HTTP 400
- **THEN** the first call returns an empty mapping, and the second raises `QdrantClientError` that names `devops_rag`

### Requirement: Project names come from one facet request
`WorkspaceIndexer.list_project_names` SHALL read the names of the projects with one facet request of `project_name`, and no scroll.

#### Scenario: The indexer
- **WHEN** the collection holds 3 points each of `owner/a`, `owner/b` and `workstation`, and `list_project_names` runs
- **THEN** it returns the three names, and the client records one call, a `facet`

### Requirement: Shared brain index reads follow the repository access rule
`brain_service._shared_records` and `read_brain_entry` SHALL read the shared Valkey brain index of `repo` only when `devops_cli.ai.rag.scope.can_read_repository(repo)` allows it. In the brain endpoint the list `service.repos` SHALL decide in its place. A refused, absent, or failing visibility lookup SHALL fail closed, return `None` without calling `brain_index_for`, and let `search_brain` serve any remembered local result marked `local`.

#### Scenario: Private repository outside the task scope is refused
- **WHEN** a run outside the task scope of `private/repo` calls `_shared_records("private/repo")` or `read_brain_entry("item:7", "private/repo")`
- **THEN** both return `None` and never call `brain_index_for`

#### Scenario: Private task repository and public repository are allowed
- **WHEN** `private/repo` is the task repository of the run, or `acme/widgets` has stored RAG visibility `public`
- **THEN** `_shared_records` returns the stored Valkey entries for that repository

#### Scenario: The brain endpoint
- **WHEN** the brain endpoint reads a private repository of `service.repos`, and a public repository that the list does not hold
- **THEN** the first read gives its entries, and the second gives none

### Requirement: Missing collection error names the cause and the fix
The message of `QdrantCollectionNotFoundError` SHALL state that Qdrant answered 404 for the collection, and that the collection does not exist or the Qdrant address is wrong. It SHALL name `devops ai rag index` and the setting `qdrant.url`.

#### Scenario: The message of the RAG index
- **WHEN** `search_points("devops_rag", ...)` runs against `serving_qdrant()` that answers HTTP 404
- **THEN** the message states the answer 404 for `devops_rag`, names `devops ai rag index` and `qdrant.url`, and says that the collection does not exist or the Qdrant address is wrong

### Requirement: Research lookup reports a missing index
The research lookup SHALL degrade on `QdrantClientError` and note that the research index is not available.

#### Scenario: The research lookup
- **WHEN** a research lookup and a research grep run on a store with no `devops_research`
- **THEN** both return a note that the research index is not available, and the store gets no collection

### Requirement: A count decides a missing collection on the HTTP status
`count_points` SHALL decide that a collection does not exist on the HTTP 404 status of the answer of the store, and never on the words of the answer. A 404 SHALL give 0. An answer with another error status SHALL raise `QdrantClientError`.

#### Scenario: A 500 whose body holds the words of a missing collection
- **WHEN** the store answers `count_points` with HTTP 500 and a body that says "not found" and "404"
- **THEN** `count_points` raises `QdrantClientError` and gives no count

#### Scenario: A 404
- **WHEN** the store answers `count_points` with HTTP 404
- **THEN** `count_points` gives 0 and raises no error

### Requirement: A collection info decides a missing collection on the HTTP status
`get_collection_info` SHALL decide that a collection does not exist on the HTTP 404 status of the answer of the store, and never on the words of the answer. A 404 SHALL give an empty answer. An answer with another error status SHALL raise `QdrantClientError`.

#### Scenario: A 500 whose body holds the words of a missing collection
- **WHEN** the store answers `get_collection_info` with HTTP 500 and a body that says "not found" and "404"
- **THEN** it raises `QdrantClientError` and gives no answer

#### Scenario: A 404
- **WHEN** the store answers `get_collection_info` with HTTP 404
- **THEN** it gives `{}` and raises no error

### Requirement: A delete decides a missing collection on the HTTP status
`delete_collection` SHALL decide that a collection does not exist on the HTTP 404 status of the answer of the store, and never on the words of the answer. A 404 SHALL give `True`, because the collection is not there. An answer with another error status SHALL raise `QdrantClientError`, and the caller SHALL NOT read the collection as deleted.

#### Scenario: A 500 whose body holds the words of a missing collection
- **WHEN** the store answers `delete_collection` with HTTP 500 and a body that says "not found" and "404"
- **THEN** it raises `QdrantClientError` and gives no answer

#### Scenario: A 404
- **WHEN** the store answers `delete_collection` with HTTP 404
- **THEN** it gives `True` and raises no error

### Requirement: The local mode names a missing collection with its ValueError
The local mode of the client carries no HTTP status. There `count_points` and `get_collection_info` SHALL give their missing result for a `ValueError` of exactly that class, which is the error that the local client raises for a collection that it does not hold.

#### Scenario: The local mode with a missing collection
- **WHEN** the local mode of the client raises `ValueError` with the words "not found" for `count_points` and for `get_collection_info`
- **THEN** `count_points` gives 0 and `get_collection_info` gives `{}`
