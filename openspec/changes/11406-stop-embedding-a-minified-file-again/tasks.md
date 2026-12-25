# Tasks

## 1. Behavior: one chunk for each line range of a symbol chunker

- [ ] 1.1 Add two tests to `tests/ai/rag/test_semantic_chunking.py`. `test_a_javascript_line_with_two_functions_gives_one_chunk` writes a `.js` file with two function declarations on one line (for example `function a(){return 1}function b(){return 2}`), chunks it with `SemanticChunker().chunk_file(path, relative_to=tmp_path)`, and asserts that the chunks of that line range number 1 and that its `symbol_names` hold `a` and `b`. `test_a_javascript_file_with_100_functions_on_one_line_has_unique_ids` writes one line of 100 function declarations named `f0` to `f99`, and asserts that no two chunks share an id, and that no two chunks share both `content` and the line range.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_semantic_chunking.py` (both tests fail before task 1.2: one chunk for each of the two symbols, and 100 chunks with one id)
- [ ] 1.2 Change `_chunk_tree_sitter_symbols` in `src/devops_cli/ai/rag/chunker.py` (`:463-538`) to group the symbols of `file_map.symbols` by the pair `(span.line_start, min(len(lines), span.line_end))` in a dict, in the order of first appearance, and to make one chunk for each group. The text is the lines of the range as today, and `symbol_names` holds the names of all symbols of the range, each one built as today (`f"{parent_scope}.{name}"` first when `parent_scope` is set, then `name`). `covered_lines`, the preamble chunk and the skip of an empty chunk stay as they are. Keep the function under the Ruff complexity and nesting caps ([Quality limits](../../../CONTRIBUTING.md#quality-limits)); move the grouping into a module-level helper beside the other helpers of the module if `C901` or `PLR1702` reaches its cap.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_semantic_chunking.py`

## 2. Behavior: an id for each piece of an over-limit chunk

- [ ] 2.1 Add `test_pieces_of_one_long_line_have_distinct_ids` to `tests/ai/rag/test_semantic_chunking.py`. It writes a `.py` file whose one line is a `def` with a body of repeated tokens longer than the token limit of the chunker (for example `def f(): return 1` followed by `+ 1` 8,000 times, well over `CONST_RAG_MAX_CHUNK_TOKENS` of 8,192), chunks it, and asserts that the chunker gives more than one chunk and that no two chunks share an id.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_semantic_chunking.py` (the test fails before task 2.2: all pieces hold the line range `1` to `1` and one id)
- [ ] 2.2 Change `_split_large_chunk` (`src/devops_cli/ai/rag/chunker.py:691-715`) to count a `part` for each `(start_line, end_line)` pair of `sub_windows` and to pass it to `_generate_id` as `_emit_window_slice` does at `:736-741`, so the first piece of a line range keeps `part=0` and each later piece of the same range gets `part=1`, `2` and so on.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_semantic_chunking.py`

## 3. Behavior: a second run embeds no chunk of a file whose symbols share a line

- [ ] 3.1 Add `test_a_second_run_embeds_no_chunk_of_a_file_whose_functions_share_a_line` to `tests/ai/rag/test_index_skip_state_from_store.py`. It writes a `.js` file with 100 function declarations on one line into the repository of `_repo`, indexes it with `_indexer(tmp_path / "pod-1", qdrant, embedder)`, then indexes it again with `_indexer(tmp_path / "pod-2", qdrant, embedder)`. It asserts that the store holds one point for each chunk that `_chunks` gives for that file, and that the second run embeds no chunk and returns the result of `_unchanged_run(skipped=1)`.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_index_skip_state_from_store.py`

## 4. Manifest: mark the built UI bundle as vendored

- [ ] 4.1 Add the line `src/devops_cli/roadmap/project_review/assets/ui/*.js linguist-vendored` to the vendored block of `.gitattributes`, beside `src/devops_cli/roadmap/project_review/assets/vendor/*.js linguist-vendored`. Keep the existing line `src/devops_cli/roadmap/project_review/assets/ui/* linguist-generated=true`: git holds one value for each attribute, so the review keeps counting the bundle as generated while the indexer leaves it out.
  - Verification: `$ git check-attr linguist-vendored linguist-generated -- src/devops_cli/roadmap/project_review/assets/ui/devops-ui.iife.js` prints `linguist-vendored: set` and `linguist-generated: true`
- [ ] 4.2 Prove that the walk of the indexer leaves the bundle out.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_workspace_indexing.py`

## Workflow follow-up

- Archive the change after every task is ticked: `uv run devops openspec archive 11406-stop-embedding-a-minified-file-again`.
- Pending an agent: after the release that holds this change is deployed, read the trace or the job log of the first `rag-ingest` run in namespace `devops` that indexes a commit whose changed files hold no `src/devops_cli/roadmap/project_review/assets/ui/*.js` file, no earlier than that deployment and no later than 24 hours after it, and post its duration in one comment on #11406; the duration shall be under 180 s.
- Pending an agent: no earlier than 24 hours and no later than 72 hours after that deployment, run `uv run devops prometheus query 'time() - max by (repo) (last_over_time(devops_cli_rag_ingest_last_success_timestamp_seconds[2h]))' --format json` and post in one comment on #11406 the age of the last success of each repository and the cause of each period above 360 s; each age shall be at most 360 s.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
