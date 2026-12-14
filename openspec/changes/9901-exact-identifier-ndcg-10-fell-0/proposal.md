# Proposal

## Why

A paired live evaluation on the #5496 retrieval eval set shows that `exact_identifier` nDCG@10 fell from `0.8625` at `3665d88e4^` to `0.7807` on `main` (`-0.0818`, 95% CI `[-0.1558, -0.0196]`, `p = 0.0270`). Recall@10 rose from `0.875` to `0.900`, so the relevant chunks stay in the top 10 and the ranking places them lower. The lexical side of the hybrid query uses sparse `qdrant/bm25` vectors, and that tokenizer does not split code identifiers. This change is necessary now because the regression is statistically significant and degrades retrieval for every user.

## What Changes

- Build a full-text index on the `content` payload field of `devops_rag` with the Qdrant `code` tokenizer and BM25 scoring, and remove the sparse `bm25` vector.
- Send the lexical prefetch as a text query on `content`.
- Add an identifier-only text prefetch with a higher RRF weight when the query holds a code identifier. A natural-language query keeps two prefetches with equal weights.
- Detect a code identifier as a token with an underscore, a dot between identifier characters, or an inner capital letter.
- Refuse the `content` text index build below Qdrant 1.20.0 with a typed error that names the live version. The index and the check are for the RAG collection and the retrieval eval collection only (a `text_index` argument of `ensure_collection`); the research store and the gold-set scorer keep their collections as they are.
- Show the live Qdrant version as the row `Qdrant Version` in `devops ai rag status`.
- Close the open issue #7755 as not planned, because this change replaces it (see Replaced items).
- Update the dry-run plan, the live retrieval eval runner, the tests and the knowledge-base documents.

This change carries a spec delta. The query body, the index schema, the `devops ai rag status` output and the `devops ai rag query --dry-run` plan are observable.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `rag-dense-bm25-fusion`: the collection schema, the point vector, the lexical prefetch and the identifier boost prefetch.
- `rag-access-scope`: the access filter in each prefetch of the new query shape.
- `rag-status`: the live Qdrant server version row.
- `ai-gateway-rag-routes`: the request that `plan_ai_rag_query` plans, with the text prefetch on `content`, the identifier prefetch and the RRF weights.

## Impact

- `src/devops_cli/config/constants.py`
- `src/devops_cli/ai/rag/qdrant.py`
- `src/devops_cli/ai/rag/identifiers.py` (new)
- `src/devops_cli/ai/rag/indexer.py`
- `src/devops_cli/ai/ai_plans.py`
- `src/devops_cli/commands/rag.py`
- `src/devops_cli/ai/benchmark/retrieval_eval_runner.py`
- `tests/ai/research/` and `tests/ai/benchmark/` cases that prove the research store and the gold-set scorer pass no text index
- `tests/support/fakes/qdrant.py`, `tests/ai/rag/`, `tests/ai/test_ai_rag_query_plan.py`, `tests/commands/test_rag_status.py` and `tests/ai/benchmark/test_retrieval_eval.py`
- `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md` and `src/devops_cli/ai/knowledge_base/devops_cli/libraries/qdrant_client.md`
- Text that the change makes false: `ARCHITECTURE.md` (the collection paragraph, the "fuses `dense` and `bm25` prefetches" clause of line 227, and the filter limit), `CONTEXT.md` (the `devops_rag` term), `docs/TESTING.md` and `src/devops_cli/ai/benchmark/gold_set_scorer.py` (the gold-set scorer), `docs/cheatsheets/ai_and_rag.md`, `src/devops_cli/ai/explain.py`, `src/devops_cli/ai/rag/retriever.py` (the `search` docstring), `src/devops_cli/ai/rag/qdrant.py` (the `search_points` docstring, "server-side dense+BM25 RRF"), `src/devops_cli/ai/ai_plans.py` (the `plan_ai_rag_query` docstring), `src/devops_cli/config/constants.py` (the comment above `CONST_RAG_PREFETCH_LIMIT`) and `src/devops_cli/models/ai.py` (the class docstring "semantic & hybrid BM25 search" and the field description "reciprocal rank fusion of BM25 and dense vectors", and the two descriptions "BM25 index" and "BM25 chunks")
- `docs/adr/0073-retrieval-stack.md`: a `Status History` line, because item 1 of its decision names the sparse `qdrant/bm25` vector
- Order with the open change `9662-return-tied-rrf-hits-in-a`, which modifies the same requirements (see `design.md`, Dependencies)

## Replaced items

Open issue #7755 (compare the Qdrant full-text BM25 with the `code` tokenizer) asks for the same full-text index. It also states that the sparse `bm25` vector config stays and that the build must not request the index below 1.20.0. This change removes the sparse vector and refuses the build with a typed error, so the two rules conflict. This change replaces #7755: the follow-up of this plan closes #7755 as not planned with a comment that names #9901.

The change fits one pull request.

## Feasibility

The premise is confirmed offline. `tests/ai/benchmark/test_retrieval_eval.py:520` scores `run_main.json` against `run_pre_rrf.json` and asserts the `exact_identifier` paired mean delta `-0.0818` within `0.001`. `tests/fixtures/kb_gold_set/evalset.json` holds 20 `exact_identifier` queries of 78.

The library supports the change. The pinned `qdrant-client==1.20.1` (`pyproject.toml:30`) exposes `TokenizerType.CODE`, `TextScoringType.BM25`, `TextIndexParams` with a `scoring` field, `TextQuery` and `Rrf` with a `weights` field. A command in this plan run printed `TextScoringType ['BM25']`, `TextQuery` with a `text` field and `Rrf` fields `dict_keys(['k', 'weights'])`. The Qdrant 1.20 release notes and the full-text search documentation cited by the alternatives check of the issue describe the `code` tokenizer and BM25 scoring. The live server version is not in this repository. The homelab repository pins the `qdrant` chart at `targetRevision: 1.20.3` in `k8s/argocd/apps/qdrant.yaml`, and a chart version is not a server version. So the change reads the server version with `devops ai rag status` and refuses an index build below 1.20.0.

## Existing Tool Considered

Qdrant (`https://github.com/qdrant/qdrant`, Apache-2.0, maintained) covers the need. The project already runs Qdrant and pins `qdrant-client==1.20.1`. The change uses the Qdrant full-text index with the `code` tokenizer and BM25 scoring, and the RRF weights of the query that the project builds. It builds no tokenizer and no BM25 scorer.

The change deletes the internal sparse `bm25` path: the `sparse_vectors_config` of `ensure_collection` (`src/devops_cli/ai/rag/qdrant.py:870`), the `bm25` branch of `_build_point_struct` (`qdrant.py:171`), the `Document` of `_build_chunk_point` (`src/devops_cli/ai/rag/indexer.py:508`), the `qdrant/bm25` prefetch of `search_points` (`qdrant.py:1035`), the `bm25` vector of `run_retrieval_eval` (`src/devops_cli/ai/benchmark/retrieval_eval_runner.py:124`) and the `bm25` prefetch of `plan_ai_rag_query` (`src/devops_cli/ai/ai_plans.py:534`), with their tests.
