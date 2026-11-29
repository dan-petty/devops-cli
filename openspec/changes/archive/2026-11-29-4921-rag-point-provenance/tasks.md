# Tasks

## 1. Point Provenance & Indexing

- [x] 1.1 Write failing tests for provenance fields, `.agents/skills/**/SKILL.md`, `default_excluded` filtering, retriever formatting, and single-source KB indexing in `tests/ai/rag/test_rag_point_provenance.py`
  - Verification: `$ uv run pytest -q --no-cov tests/ai/rag/test_rag_point_provenance.py`
- [x] 1.2 Add `commit`, `doc_class`, `generated_from`, `adr_status`, and `default_excluded` fields and payload indexes (`constants.py`, `models.py`, `indexer.py`, `ingest.py`), include `.agents/skills/**/SKILL.md`, and remove bundled KB duplication (`indexer.py`, `kb_sync.py`)
  - Verification: `$ uv run pytest -q --no-cov tests/ai/rag/test_rag_point_provenance.py tests/ai/rag/test_rag_ingest.py`
- [x] 1.3 Add `default_excluded` `must_not` filter and format provenance fields in `SemanticRetriever` (`retriever.py`), and align existing filter/KB tests
  - Verification: `$ uv run pytest -q --no-cov tests/ai/rag/ tests/ai/test_kb.py tests/commands/test_ai_rag_commands.py`

## 2. Documentation & Validation

- [x] 2.1 Update RAG documentation in `k8s/README.md` and `ARCHITECTURE.md` and regenerate CLI docs if help text changed
  - Verification: `$ uv run devops ci --check --only docs`
- [x] 2.2 Validate OpenSpec change and CI gates
  - Verification: `$ uv run openspec validate 4921-rag-point-provenance --strict && uv run devops ci --check --only openspec,lint,typecheck,format,test-tree`
