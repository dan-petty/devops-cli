# Tasks

## 1. Behavior: index the lines outside symbols of tree-sitter files

- [x] 1.1 Add failing coverage tests to `tests/ai/rag/test_semantic_chunking.py` for the tree-sitter path of `src/devops_cli/ai/rag/chunker.py`. Add one test for each language of #11466: a shell fixture with a function and non-empty lines outside it, a JavaScript fixture with functions and non-empty lines outside them, a TypeScript fixture with functions and non-empty lines outside them, and an OpenTofu fixture with a `resource` block and a top-level `terraform` block outside a symbol. Each test chunks the fixture with `SemanticChunker().chunk_file(path, relative_to=tmp_path)` and asserts that every non-empty line number of the fixture is in the line range of at least one chunk. Add a test for the `a.sh` fixture of #11466 that asserts one chunk contains the `kubectl get pods -n example` line. Assert in each test that no two chunks share an id.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_semantic_chunking.py` (the coverage tests fail before task 1.3 because the lines after the functions are in no chunk)
- [x] 1.2 Add regression tests to `tests/ai/rag/test_semantic_chunking.py`. Add `test_a_shell_preamble_keeps_each_line_in_one_chunk`, which writes a shell fixture with four preamble lines followed by a function, chunks it, asserts that each preamble line is in exactly one chunk, and asserts that all chunk ids are unique. Add `test_a_fully_covered_file_keeps_its_chunks`, which writes a JavaScript file whose non-empty lines all lie inside its function symbols, chunks it, and asserts the exact chunk line ranges, texts and unique ids with no extra chunk. Add `test_blank_and_closing_bracket_spans_make_no_chunk`, which writes a JavaScript fixture with two functions, a blank line and a stray `}` between them, and a trailing `});` line, chunks it, and asserts that only the function line ranges become chunks and that no chunk covers the blank or closing-bracket lines.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_semantic_chunking.py`
- [x] 1.3 Change `src/devops_cli/ai/rag/chunker.py`. Add the module-level table `_CLOSING_BRACKET_CHARS = frozenset(")]};,")` and the helper `_span_has_indexable_lines(span_lines: list[str]) -> bool` beside `_uncovered_line_spans` (`:234`); the helper returns false when every non-empty line holds only characters of that table and true otherwise. In `_chunk_tree_sitter_symbols` (`:501-568`), after the preamble chunk is inserted at `:566`, call `covered_lines.update(range(1, preamble_end + 1))`. After the preamble block and before `return chunks`, iterate over `_uncovered_line_spans(len(lines), covered_lines)`, skip a span when `_span_has_indexable_lines(lines[span_start - 1 : span_end])` is false, pass `"\n".join(lines[span_start - 1 : span_end])` to `self._chunk_line_window(..., language=language, category=category, project_name=project_name, start_line=span_start)`, extend `chunks` with its result, and sort `chunks` by `(chunk.start_line, chunk.end_line)`. Keep the method under the Ruff complexity and nesting caps of [Quality limits](../../../CONTRIBUTING.md#quality-limits).
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_semantic_chunking.py tests/ai/rag/test_polyglot_chunking.py`

## 2. Verification

- [x] 2.1 Run the RAG tests after the implementation to prove that the existing chunker tests still pass.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/`
- [x] 2.2 Run the repository lint gate after the implementation to prove typing, style and OpenSpec validation.
  - Verification: `$ make lint`

## Workflow follow-up

- Archive the change after every task is ticked: `uv run devops openspec archive 11466-index-the-lines-outside-a-symbol`.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/ai/rag/test_semantic_chunking.py` on `origin/main` and post in one comment on #11466 the result of the file and the count of passed tests; the tests shall pass.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
