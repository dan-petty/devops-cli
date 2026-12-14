# Design

## Context

See `proposal.md` for the regression and the goal. The current hybrid query sends a dense prefetch and a sparse `qdrant/bm25` prefetch to Qdrant (`src/devops_cli/ai/rag/qdrant.py:1035`). The collection creates the sparse `bm25` vector (`qdrant.py:870`), the indexer attaches a `Document` to each point (`src/devops_cli/ai/rag/indexer.py:508`), the client converts a `bm25` mapping to that `Document` (`qdrant.py:171`), the live eval runner attaches the same vector (`src/devops_cli/ai/benchmark/retrieval_eval_runner.py:124`) and the dry-run plan shows the same prefetch (`src/devops_cli/ai/ai_plans.py:534`).

The sparse tokenizer does not split identifiers, so an exact identifier is one token that does not match the tokenized text. The checked-in runs show the result: `tests/ai/benchmark/test_retrieval_eval.py:520` asserts the `exact_identifier` paired mean delta `-0.0818`, and `tests/fixtures/kb_gold_set/evalset.json` holds 20 `exact_identifier` queries of 78.

The pinned client is `qdrant-client==1.20.1` (`pyproject.toml:30`). The client exposes `TokenizerType.CODE`, `TextScoringType.BM25`, `TextIndexParams` with `scoring`, `TextQuery` and `Rrf` with `weights`. A command in this plan run printed `TextScoringType ['BM25']`, `TextQuery` with a `text` field, and `Rrf` fields `dict_keys(['k', 'weights'])`. The server must run Qdrant 1.20.0 or later to hold the `code` tokenizer; no repository file pins the live version.

## Goals / Non-Goals

**Goals:**

- Recover `exact_identifier` nDCG@10 to `0.85` or more on the #5496 eval set with no fall in `natural_language` or `code_behaviour`.
- Keep one fused Qdrant query, with the access filter in each prefetch.
- Keep one lexical path: the Qdrant `content` text index.
- Read the live server version and refuse a text index that the server cannot hold.

**Non-Goals:**

- No project-side BM25 scorer, tokenizer or reranker.
- No change to the embedding model, the corpus or the eval set.
- No compatibility with the sparse `bm25` path.
- No live server upgrade in this change. The release agent upgrades Qdrant if `devops ai rag status` shows a version below `1.20.0`.

## Decisions

### 1. A `content` full-text index with the `code` tokenizer and BM25 scoring

`CONST_RAG_PAYLOAD_INDEXES` (`src/devops_cli/config/constants.py:3241`) gets one entry for `content` with the schema `{"type": "text", "tokenizer": "code", "scoring": {"type": "bm25"}}`. `_ensure_payload_indexes` (`qdrant.py:886`) builds `qmodels.TextIndexParams(**schema)` for a mapping schema, as it builds `PayloadSchemaType` for a string schema. The `code` tokenizer is the Qdrant 1.20 tokenizer that the issue's alternatives check cites (`https://qdrant.tech/blog/qdrant-1.20.x`); it splits an identifier at a case change and at an underscore and indexes the full identifier. BM25 scores the `content` field, and `TextScoringParams` records the document length for the `k1` and `b` normalization (`qdrant_client.http.models.models.TextScoringParams`).

### 2. The lexical prefetch is a text query on `content`

`search_points` (`qdrant.py:1003`) replaces the `Document(..., model="qdrant/bm25")` prefetch with `Prefetch(query=TextQuery(text=query_text), using=CONST_RAG_TEXT_INDEX_FIELD, limit=prefetch_limit, filter=query_filter)`. The serialized query is `{"text": "<query>"}`, and `using` names the payload field. The dense prefetch stays `using="dense"`. The request keeps one `RrfQuery(rrf=Rrf(k=rrf_k, weights=[...]))`, the `limit`, the payload include-list and no score threshold.

### 3. An identifier-only prefetch with a higher RRF weight

A new module `src/devops_cli/ai/rag/identifiers.py` holds `find_code_identifier(query: str) -> str | None`. It reads a token as `[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)*`, so a trailing sentence dot is not part of the token, and it returns the first token that holds `_`, holds `.`, or matches `[a-z][A-Z]`. `search_points` adds `Prefetch(query=TextQuery(text=identifier), using=CONST_RAG_TEXT_INDEX_FIELD, limit=prefetch_limit, filter=query_filter)` when the function returns a token, and sets the RRF weights to `[1.0, 1.0, CONST_RAG_IDENTIFIER_RRF_WEIGHT]`. A query with no identifier keeps `[1.0, 1.0]`. `plan_ai_rag_query` (`ai_plans.py:509`) calls the same function, so the plan and the search agree.

`CONST_RAG_IDENTIFIER_RRF_WEIGHT` is `2.0` in `src/devops_cli/config/constants.py`, because `qdrant.py` and `ai_plans.py` read it. A rare full identifier ranks an exact match first in its own list; the weight gives that list twice the contribution of the lexical list. `2.0` is the first value; the post-release eval measures it (see Open Questions).

### 4. Remove the sparse `bm25` vector

`ensure_collection` (`qdrant.py:825`) drops `sparse_vectors_config`. `_build_chunk_point` (`indexer.py:457`) returns `{"dense": vector}`. `_build_point_struct` (`qdrant.py:171`) drops the `bm25` mapping conversion. `run_retrieval_eval` (`retrieval_eval_runner.py:91`) drops the `bm25` vector and keeps the `content` payload. The tests of the old path are deleted with it.

### 5. Refuse the text index below Qdrant 1.20.0

`QdrantClient.get_server_version` calls `client.info()` through `_execute_with_retry` and returns `VersionInfo.version`. `_ensure_payload_indexes` calls it once when the `content` index is absent, compares `packaging.version.Version(version)` with `Version("1.20.0")`, and raises `QdrantServerTooOldError` with the live version before any `create_payload_index` request. A version that `Version` cannot parse raises the same error, because the build cannot prove that the server holds the tokenizer. The guard is after the local-mode early return, so the in-memory client keeps its current path.

### 6. Show the version in `devops ai rag status`

`status_cmd` (`src/devops_cli/commands/rag.py:582`) adds `["Qdrant Version", version]` to the rows, where `version` is `get_server_version()` when the store is alive and `—` otherwise. A failed version request shows `—` and does not fail the command. `plan_ai_rag_status` (`ai_plans.py:558`) adds `GET <qdrant.url>/` beside `GET <qdrant.url>/collections`, so the plan names the new request.

## Rejected alternatives

- **Keep the sparse `qdrant/bm25` vector.** The sparse tokenizer is the cause of the fall, and the prefetch at `src/devops_cli/ai/rag/qdrant.py:1046` would keep the `-0.0818` ranking.
- **Build a project-side BM25 with a code tokenizer.** It adds a second scorer and tokenizer that Qdrant already serves, and the dense and lexical lists would no longer share one query. The repository already runs Qdrant and pins `qdrant-client==1.20.1` (`pyproject.toml:30`).
- **Rerank the top 10 in project code.** It adds a second round trip and code that each test must fake (`src/devops_cli/ai/rag/retriever.py:335`), for the ranking that one weighted prefetch gives.
- **Use the BM25 term weight alone.** The lexical prefetch holds the identifier with the other query words (`qdrant.py:1035`), so an exact match keeps no extra weight.
- **Fall back to the sparse vector below Qdrant 1.20.0.** It adds two lexical paths, two rankings and two tests, and the sparse path is the one that lost the ranking.
- **State a server version in the plan.** No repository file pins the live server version; `pyproject.toml:30` pins the client only. The status command and the guard read the live value.

## Risks / Trade-offs

- **The `2.0` weight may not reach `0.85`.** The post-release eval measures it. A weight that does not reach the target is a follow-up that changes `CONST_RAG_IDENTIFIER_RRF_WEIGHT`; it changes no spec, because the spec requires only a weight above the lexical weight.
- **The live server may be below `1.20.0`.** `devops ai rag status` reads the version, and the index build refuses a version below `1.20.0`. The release agent upgrades the `qdrant` release in stack `llm` (`src/devops_cli/commands/k8s/stack_lifecycle.py:254`) before the post-release proof.
- **An existing collection keeps the sparse vector configuration.** The new points and the new text index use the new path, and the release check rebuilds the collection with `devops ai rag clear --force` and `devops ai rag index`. The old sparse vector is unused after the rebuild.
- **The `code` tokenizer on the live server is not proven offline.** The client model and the Qdrant 1.20 documentation show the tokenizer, and the live eval is the proof. The guard keeps an old server from an index build that cannot hold it.
- **The text index build takes time on a large collection.** The index is built once with `wait=True` through the existing retry path. Later index runs see the field in the payload schema and skip the build.

## Migration Plan

1. Merge the change.
2. Run `uv run devops ai rag status` and read the `Qdrant Version` row. If the version is below `1.20.0`, upgrade the `qdrant` release in stack `llm`.
3. Run `uv run devops ai rag clear --force` and `uv run devops ai rag index` on the live store. The clear removes the old collection and its sparse vector configuration; the index run creates the collection with the `content` text index and writes points with the dense vector only.
4. Run the #5496 live retrieval eval against a `main` run that holds the change and the `3665d88e4^` baseline run.

Rollback: revert the change and rebuild the collection with the previous code. No data migration exists, because the collection is built from the corpus.

## Open Questions

- **What is the live Qdrant server version?** No repository file pins it. The plan cannot read the live cluster. `devops ai rag status` reads it before the index build and the post-release proof.
- **Does the `2.0` identifier weight reach `0.85` nDCG@10?** The plan cannot run the live eval. The post-release check is the proof; a value that misses the target is a follow-up that changes the constant, not the query shape or the specs.
