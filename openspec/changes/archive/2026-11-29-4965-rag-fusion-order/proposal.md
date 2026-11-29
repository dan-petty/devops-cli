# Proposal: #4965

## Why
With default settings (`hybrid=True`), `SearchReranker` in `src/devops_cli/ai/rag/reranker.py` re-sorts hits by weighted feature scores (vector similarity, token overlap, fixed symbol/declaration/intent boosts), overriding the reciprocal-rank-fusion (RRF) ordering produced by `hybrid_search_results`. Evaluation on #4961 showed the weighted reranker drops retrieval quality (nDCG@10 `0.386` vs `0.468` dense, MRR@10 `0.423` vs `0.557`). Closes #4965.

## What Changes
- Remove `SearchReranker` and its weighted scoring helpers from `src/devops_cli/ai/rag/reranker.py`, leaving an empty module docstring.
- Remove `DEFAULT_RERANKER_*` constants from `src/devops_cli/config/defaults.py`.
- Remove the `reranker` constructor parameter, `rerank` method parameters, and `rag.rerank` span attribute from `SemanticRetriever` in `src/devops_cli/ai/rag/retriever.py`, keeping hybrid RRF ordering (`hybrid=True` default, `fetch_limit = max(k * 3, 10) if hybrid else k`) as the final order.
- Remove `rerank=False` from `src/devops_cli/ai/benchmark/gold_set_scorer.py` and update RAG tests.

## Capabilities
- `rag-fusion-order` (new): specify final RRF ordering, absence of `SearchReranker` and `DEFAULT_RERANKER_*` constants, and `TypeError` refusal of removed `rerank` / `reranker` parameters.

## Impact
- `SemanticRetriever.search` and `retrieve_context` return RRF fused order directly when `hybrid=True` and raw score order when `hybrid=False`.
- Post-deploy eval and 7-day latency check remain tracked by `#6287`.
- Rollback: `git revert`.

## Feasibility
- Inspected all occurrences of `SearchReranker`, `DEFAULT_RERANKER_`, and `rerank` across `src/`, `tests/`, `ARCHITECTURE.md`, and `docs/`. None exist in `ARCHITECTURE.md` or `docs/CONFIGURATION.md`.

## Existing Tool Considered
- Uses existing `hybrid_search_results` RRF implementation in `src/devops_cli/ai/rag/retriever.py`; deletes superseded weighted scoring code without adding dependencies.
