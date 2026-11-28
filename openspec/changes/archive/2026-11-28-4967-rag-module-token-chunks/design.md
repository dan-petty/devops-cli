# Design

## Decisions
1. **Cover all uncovered Python spans after `<module>` preamble with `_chunk_line_window`.**
   In `_chunk_python`, include top-level decorator lines with their `ClassDef`/`FunctionDef`/`AsyncFunctionDef` nodes, keep the existing `<module>` preamble chunk (`lines[0:min(first_covered - 1, 60)]` when non-empty; split by `_split_window_by_token_limit` or bounded within `max_tokens` when needed), record preamble lines as covered, and pass each contiguous uncovered line range `(span_start, span_end)` through `_chunk_line_window(..., start_line=span_start)` before sorting chunks by `(start_line, end_line)`.
2. **Token-unit sliding window with `CONST_RAG_MAX_CHUNK_TOKENS` clamp in `_chunk_line_window`.**
   Compute `window_tokens = max(1, min(self.chunk_size, self.max_tokens, CONST_RAG_MAX_CHUNK_TOKENS))` and `overlap_tokens = max(0, min(self.chunk_overlap, window_tokens - 1))`. Fast-path whole spans whose trimmed text is already `<= window_tokens` in a single `count_chunk_tokens` call; otherwise estimate using per-line `count_chunk_tokens(line) + 1` and verify exact boundaries with `count_chunk_tokens` on the joined slice so every emitted chunk is `<= window_tokens` without needing `_split_large_chunk`. Any single line exceeding `window_tokens` is split immediately via `_split_window_by_token_limit`.
3. **Token-unit settings descriptions in `AIRAGConfig`.**
   Add `description` strings naming `tokens` (`count_chunk_tokens`) on `AIRAGConfig.chunk_size` and `AIRAGConfig.chunk_overlap`, and regenerate `docs/CONFIGURATION.md`.

## Rejected alternatives
- **Raising the hardcoded 60-line preamble limit**: still truncates large files like `constants.py` and duplicates functions/classes that follow.
- **Measuring `chunk_size` in characters or lines**: characters cannot bound token count cleanly across dense symbols/code, and line counts allow chunks to exceed the 8,192-token limit.
- **Adopting `feyninc/chonkie`**: adds a disallowed third-party dependency without guaranteeing module-level statement coverage or `CONST_RAG_MAX_CHUNK_TOKENS` clamping.
