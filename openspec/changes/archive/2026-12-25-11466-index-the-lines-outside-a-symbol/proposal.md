# Proposal

## Why

Issue #11466 reports that `SemanticChunker` indexes only the lines of symbols in a shell, TypeScript, JavaScript or OpenTofu file, so the top-level lines of a script are absent from the search index. A probe of this checkout on the `a.sh` fixture of the issue returns one chunk for the function `check` on line 5 and no chunk for lines 6 and 7, which hold the `kubectl` command and its call.

## What Changes

- Add an uncovered-span pass to `_chunk_tree_sitter_symbols` (`src/devops_cli/ai/rag/chunker.py:501`) that uses `_uncovered_line_spans` (`:234`) and the token-bounded line window that `_chunk_python` uses for its uncovered spans.
- Record the lines of a module preamble chunk in `covered_lines` so the uncovered-span pass does not duplicate them and each chunk of a file keeps a unique id.
- Skip an uncovered span whose lines are blank or whose non-empty lines hold only closing brackets or closing punctuation.
- Add tests in `tests/ai/rag/test_semantic_chunking.py` for non-empty line coverage of shell, JavaScript, TypeScript and OpenTofu fixtures, preamble line ownership, unique ids, unchanged chunks of fully covered files, and blank or closing-bracket spans that make no chunk.
- Add the requirements of this behavior to the `rag-index` capability.

This change carries a spec delta because the chunks that a search reads and the set of lines that an index stores are observable behavior.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `rag-index`: the symbol chunker adds chunks for lines outside symbols, keeps a module preamble line in one chunk, keeps ids unique and leaves fully covered files unchanged.

## Impact

- `src/devops_cli/ai/rag/chunker.py`: `_chunk_tree_sitter_symbols` and one module-level helper with its closing-punctuation table for uncovered spans.
- `tests/ai/rag/test_semantic_chunking.py`: new tests for the language coverage and the chunk invariants.
- `openspec/specs/rag-index/spec.md`: the requirements that the change adds at archive.
- The change fits one pull request. It adds no dependency, deletes no internal code, and changes no command, option or message.

## Feasibility

**Premise verdict:** holds

The premise is confirmed in this checkout on 2026-12-25. `_chunk_tree_sitter_symbols` (`src/devops_cli/ai/rag/chunker.py:501-568`) returns only the joined symbol chunks and the optional module preamble chunk, and it never calls `_uncovered_line_spans`. Its preamble block (`:547-567`) inserts one chunk at line 1 and does not update `covered_lines`. `_chunk_python` (`:437-499`) already calls `_uncovered_line_spans` (`:234`) at `:483` and passes each span to `_chunk_line_window` (`:863`). A `SemanticChunker().chunk_file` probe on the reproduction fixture of #11466 returns a chunk for line 5 only and no chunk for the `kubectl` line 6. The fault is in this project's own chunker. The change affects the existing tree-sitter symbol path and changes no library.

## Existing Tool Considered

The alternatives check of 2026-12-25 in the body of #11466 records the verdict `none` and no open tool that indexes the lines outside symbols across shell, JavaScript, TypeScript and OpenTofu. The change edits the project's own `SemanticChunker`, so it adopts no tool. The cost to build and keep the pass is about 1 to 2 hours of agent time and fewer than 5,000 tokens, as the Proposed design of the issue states. The change deletes no internal code.
