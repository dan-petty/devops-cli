# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for 300 module constants, repository Python line coverage (>= 0.98 overall, >= 0.95 for `constants.py` and `defaults.py`), 512-token line windows, settings token descriptions, and 16,000-token clamping
  - Verification: `$ uv run devops ci test tests/ai/rag/test_semantic_chunking.py tests/ai/rag/test_chunker_properties.py`
- [x] 1.2 Implement Python uncovered-span chunking, token-unit `_chunk_line_window` with clamping, and `AIRAGConfig` descriptions
  - Verification: `$ uv run devops ci test tests/ai/rag/`

## 2. Documents and Verification

- [x] 2.1 Regenerate `docs/CONFIGURATION.md` and run static checks and `fail-to-pass`
  - Verification: `$ uv run devops ci --check --only docs,openspec,lint,format,typecheck && uv run devops ci fail-to-pass --base origin/main`
