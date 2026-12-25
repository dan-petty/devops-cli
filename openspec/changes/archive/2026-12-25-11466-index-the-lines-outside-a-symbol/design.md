# Design

## Context

`_chunk_tree_sitter_symbols` (`src/devops_cli/ai/rag/chunker.py:501-568`) parses a file with the tree-sitter engine, makes one chunk for each joined range of symbol lines (`:527-545`), adds a module preamble chunk before the first symbol (`:547-567`), and returns. It never calls `_uncovered_line_spans`, so a non-empty line outside every symbol is absent from the result.

`_chunk_python` (`:437-499`) already computes uncovered spans with `_uncovered_line_spans` (`:234`) at `:483` and passes each span to `_chunk_line_window` (`:863`) with `start_line=span_start` at `:488-495`. `_uncovered_line_spans` returns contiguous 1-indexed spans that are not in `covered_lines`.

The tree-sitter preamble block inserts a chunk at line 1 (`:566`) but does not add its lines to `covered_lines`; `covered_lines` is updated only for symbol chunks at `:545`. A naive uncovered-span pass therefore repeats the preamble lines. `_generate_id` (`:937-949`) builds an id from the project, the path and the line range, so two chunks with the same line range share an id.

`_chunk_line_window` starts at the first non-empty line (`:881-886`) and calls `_create_window_chunk` (`:685`) for each window. A span that holds only blank lines returns no chunk because of `:881-883`. A span that holds a lone closing bracket line is non-empty, so passing it to `_chunk_line_window` would make a chunk.

## Goals / Non-Goals

**Goals:**

- Add a chunk for each uncovered span that has indexable lines, with the token-bounded line-window splitting of the Python path.
- Keep each module preamble line in one chunk and keep each chunk id of a file unique.
- Keep the chunks of a file whose non-empty lines all lie in symbol or preamble chunks unchanged.
- Add no chunk for an uncovered span of blank lines or of closing brackets only.
- Prove the behavior with tests in `tests/ai/rag/test_semantic_chunking.py`.

**Non-Goals:**

- Change the Python AST chunker, the YAML chunker, the Markdown chunker, the line-window chunker or the symbol-range joining rules.
- Change `_chunk_line_window` for other callers.
- Change a command, an option, a message, a dependency or the indexer.

## Decisions

### Add an uncovered-span pass after the preamble

In `_chunk_tree_sitter_symbols`, after the preamble block, iterate
`_uncovered_line_spans(len(lines), covered_lines)`. For each span, skip it when
`_span_has_indexable_lines` is false; otherwise pass its lines to
`self._chunk_line_window(span_content, file_path, language=language, category=category,
project_name=project_name, start_line=span_start)` and extend `chunks` with the result. Sort
`chunks` by `(c.start_line, c.end_line)` before returning, as `_chunk_python` does at `:498`.

The pass reuses the existing `_uncovered_line_spans` helper (`:234`), so the tree-sitter path and
the Python path compute spans the same way. `_chunk_line_window` applies the configured token window
and clamps it to `CONST_RAG_MAX_CHUNK_TOKENS` (`:878`), so a long uncovered region is split without
an extra token path. The symbol chunks and preamble chunk are already in ascending line order; a
sort keeps that order when there is no uncovered chunk.

### Record the preamble lines as covered

Inside the `if preamble_content:` block after `chunks.insert(0, preamble_chunk)` (`:566`), add
`covered_lines.update(range(1, preamble_end + 1))`. `_chunk_python` does the same at `:481`. Then
the uncovered-span pass cannot see the preamble lines. Without this update, `_chunk_line_window`
gets span `1..preamble_end`, creates a second chunk for the same line range as the preamble chunk,
and `_generate_id` (`:946`) gives both the same id because the raw id string is equal.

### Skip blank and closing-bracket-only spans in the tree-sitter pass

Add a module-level frozen table `_CLOSING_BRACKET_CHARS = frozenset(")]};,")` and a helper
`_span_has_indexable_lines(span_lines: list[str]) -> bool`. The helper returns false when no line
has a character that is not whitespace or in `_CLOSING_BRACKET_CHARS`, and true otherwise. It skips
the span when it returns false. This drops a span of blank lines, a lone `}` or `]`, and a line such
as `});`, while it keeps a line that holds an opening bracket, a word or a comment.

The predicate stays local to the uncovered-span pass. A line with only `}` outside every symbol
still makes no chunk, so the chunk set of a file that symbols cover fully does not grow when the
file has a stray separator line. A non-empty line with code text is always passed to
`_chunk_line_window`.

### Keep chunk ids unique

After the preamble update, every uncovered span holds lines that no symbol chunk and no preamble
chunk covers, and separate spans hold disjoint line ranges. `_chunk_line_window` gives each window
its own line range and counts a `part` when two pieces share one range (`:754-831`); `_split_large_chunk`
does the same for a chunk that splits later (`:721-752`). Because `_generate_id` (`:946`) includes
the line range and the part, no new chunk shares an id with a symbol chunk, a preamble chunk or
another uncovered chunk of the file.

## Risks / Trade-offs

- Files with lines outside symbols get new chunks, so the first index run after deployment re-embeds
  those files once. This is the intended behavior; the existing index skip logic counts the stored
  points against `file_chunks`.
- A closing-bracket-only line is still absent from the index by design. The acceptance criteria ask
  for no chunk for that span.
- A file with an existing symbol chunk and no uncovered indexable lines keeps its text, line ranges
  and ids. Sorting and the new skip do not change the symbol or preamble chunks.

## Rejected alternatives

- **Raise the preamble line limit instead of adding an uncovered-span pass.** The preamble block at
  `src/devops_cli/ai/rag/chunker.py:548-567` reads only lines before `min(covered_lines)`, so it
  never reaches a line between two symbols or after the last symbol. A probe of the `a.sh` fixture
  of #11466 keeps lines 6 and 7 out of every chunk under the current code, and a larger limit would
  still miss them.
- **Add a line-window chunk for the whole file beside the symbol chunks.** `_chunk_line_window`
  starts at the first non-empty line (`:881-886`), so it would emit a chunk over lines already held
  by symbol chunks. That changes the chunks of a fully covered file and breaks the requirement that
  such a file keeps its chunks.
- **Skip the preamble update and let the uncovered-span pass cover the preamble.** `_uncovered_line_spans`
  (`:234`) would return `1..preamble_end`, and `_chunk_line_window` would make a second chunk with
  that line range. `_generate_id` (`:946-949`) would give the preamble chunk and the new chunk the
  same id because neither call passes a `part`, so the file would carry a duplicate id and duplicate
  text.
- **Put the closing-bracket skip inside `_chunk_line_window`.** `_chunk_python` calls that method at
  `:488`, the YAML and docs fallbacks call it at `:584`, `:628` and `:638`, and the no-symbol
  fallback calls it at `:302` and `:347`. A global filter would drop a file that holds only a
  closing bracket from those paths and change behavior outside this issue.

## Open Questions

None.
