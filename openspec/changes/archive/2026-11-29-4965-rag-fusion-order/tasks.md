# Tasks

## 1. Behavior

- [x] 1.1 Update `tests/ai/rag/test_embedding_model_compatibility.py`, `test_hybrid_search.py`, and `test_rag_point_provenance.py` to require fusion ordering, absence of `SearchReranker`/`DEFAULT_RERANKER_*`, and rejection of `rerank`
  - Verification: `$ uv run pytest tests/ai/rag/test_embedding_model_compatibility.py tests/ai/rag/test_hybrid_search.py tests/ai/rag/test_rag_point_provenance.py`
- [x] 1.2 Remove `SearchReranker`, `DEFAULT_RERANKER_*`, and `rerank` parameters from `reranker.py`, `defaults.py`, `retriever.py`, and `gold_set_scorer.py`
  - Verification: `$ uv run pytest tests/ai/rag/`

## 2. Documents

- [x] 2.1 Archive the OpenSpec change and verify CI gates pass
  - Verification: `$ uv run devops ci --check --no-cache --only lint,format,typecheck,docs,openspec,test-tree,constructs`
