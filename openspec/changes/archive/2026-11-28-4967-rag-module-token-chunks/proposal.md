# Proposal: #4967

## Why
`SemanticChunker._chunk_python` currently extracts only top-level functions, classes, and a preamble up to 60 lines (`src/devops_cli/ai/rag/chunker.py:381-428`). Module-level statements, constants, and settings definitions past line 60 are never indexed (`constants.py` coverage is 0.021, `defaults.py` is 0.038, and overall `src/` Python line coverage is 0.905). In addition, `_chunk_line_window` treats `ai.rag.chunk_size` and `ai.rag.chunk_overlap` as line counts instead of tokens, allowing large line windows to exceed the `CONST_RAG_MAX_CHUNK_TOKENS` (8,192-token) embedding cap before `_split_large_chunk` runs.

## What Changes
- Extend `SemanticChunker._chunk_python` in `src/devops_cli/ai/rag/chunker.py` to keep the `<module>` preamble chunk and group all remaining non-function/non-class lines into token-window chunks via `_chunk_line_window`.
- Update `_chunk_line_window` to interpret `chunk_size` and `chunk_overlap` in tokens counted by `count_chunk_tokens` and clamp the effective window to `CONST_RAG_MAX_CHUNK_TOKENS` (8,192) and `self.max_tokens` so no emitted line-window chunk needs post-hoc splitting.
- Add token-unit `description` fields to `AIRAGConfig.chunk_size` and `AIRAGConfig.chunk_overlap` in `src/devops_cli/config/settings.py`, and regenerate `docs/CONFIGURATION.md`.
- Update chunker unit/property tests in `tests/ai/rag/` to cover 300 module-level constant lines, overall repository Python coverage >= 0.98 (`constants.py` and `defaults.py` >= 0.95), 512-token windows, and 16,000-token clamping.

## Capabilities
- Modified: `rag-index` — Python module-level code chunking coverage, token-based `chunk_size`/`chunk_overlap` line windowing, and `CONST_RAG_MAX_CHUNK_TOKENS` window clamping.

## Impact
- Runtime: `src/devops_cli/ai/rag/chunker.py`, `src/devops_cli/config/settings.py`.
- Documentation: `docs/CONFIGURATION.md` (`uv run devops docs generate`).
- Tests: `tests/ai/rag/test_semantic_chunking.py`, `tests/ai/rag/test_chunker_properties.py`.

## Feasibility
Confirmed against `src/devops_cli/ai/rag/chunker.py` and `src/devops_cli/config/settings.py` on `origin/main`:
- Measured baseline non-empty Python line coverage: `constants.py` = 0.021 (123/5955), `defaults.py` = 0.038 (55/1431), overall `src/**/*.py` = 0.905 (292794/323502).
- `count_chunk_tokens` and `CONST_RAG_MAX_CHUNK_TOKENS` (`8192`) already exist in `chunker.py` and `config/constants.py`.
- The deferred live Qdrant/nDCG@10 check is tracked separately in #5954.

## Existing Tool Considered
Rejected `feyninc/chonkie` (alternatives verdict `partly`): it does not guarantee coverage of module-level statements after the preamble, defines no `ai.rag.chunk_size` configuration schema, does not enforce clamping below `CONST_RAG_MAX_CHUNK_TOKENS`, and adds a new dependency ruled out by #4967. Extending the existing `ast` + `count_chunk_tokens` chunker adds no dependency (cost ~60 lines plus tests).
