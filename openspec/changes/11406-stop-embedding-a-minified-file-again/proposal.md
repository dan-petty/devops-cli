# Proposal

## Why

Issue #11406 reports that each `rag-ingest` run that finds a new commit in dan-petty/devops-cli takes more than 4 minutes and sometimes 10, because the chunker gives many chunks of the minified UI bundle one id. The store keeps one point for each id, so `_read_stored_files` (`src/devops_cli/ai/rag/indexer.py:540`) never counts the file complete and each run chunks and embeds it again. A run that starts every 3 minutes with `concurrencyPolicy: Forbid` then skips the next starts, the last success of all repositories is older than 360 seconds, and the alert `RagIngestBehind` (rule in #11326, open) fires.

On 2026-12-25 the chunker of this checkout gives `7088` chunks of `src/devops_cli/roadmap/project_review/assets/ui/devops-ui.iife.js` (376,627 bytes) with `46` distinct ids over `46` line ranges, in 156.7 s of wall time. The tree-sitter pass finds `1624` symbols on `48` line ranges in 286 lines whose longest line is 147,685 characters. Some of these ranges hold others, and some only share their first or last line with others.

## What Changes

- Make the symbol chunker of a non-Python language join the line ranges of the symbols that share a line, and return one chunk for each joined range, with the names of all its symbols in `symbol_names`, instead of one chunk for each symbol. A minified line holds many symbols, so one chunk for each symbol repeats the same lines. The joined ranges share no line, so a nested symbol makes no chunk of its own, and two functions that meet on one line come in one chunk.
- Give each piece of a chunk that exceeds the token limit its own id, so the pieces of one long line no longer share the id of the line range.
- Mark `src/devops_cli/roadmap/project_review/assets/ui/*.js` as `linguist-vendored` in `.gitattributes`, so `devops ai rag index` leaves the built UI bundle out of the index. The indexer already leaves out each file with that attribute (`_SKIPPED_ATTRIBUTES` at `src/devops_cli/ai/rag/indexer.py:69`).
- Add tests in `tests/ai/rag/test_semantic_chunking.py` for the ids and the text of a JavaScript file whose functions share one line, for a nested symbol and a split outer chunk, for two functions that meet on one over-limit line, and for the pieces of one over-limit line; add a test in `tests/ai/rag/test_index_skip_state_from_store.py` that a second run against the same store with an empty cache embeds 0 chunks of such a file.

This change carries a spec delta because a chunk, its id and the set of files that a run embeds are behavior that a run and its store show. The `rag-index` capability states them.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `rag-index`: the symbol chunker gives one chunk for each joined line range with the names of all its symbols, including nested symbols, each piece of an over-limit chunk has an id of its own, and the repository marks the built UI bundle `linguist-vendored` so the indexer leaves it out.

## Impact

- `src/devops_cli/ai/rag/chunker.py`: `_chunk_tree_sitter_symbols` (`:463-538`) and `_split_large_chunk` (`:691-715`).
- `.gitattributes`: one new line for `src/devops_cli/roadmap/project_review/assets/ui/*.js`, and the comment of the vendored block.
- `src/devops_cli/ai/rag/indexer.py:64-68` and `src/devops_cli/ai/knowledge_base/devops_cli/tasks/rag_context_indexing.md:68`: the texts that say which files are vendored.
- `tests/ai/rag/test_semantic_chunking.py` and `tests/ai/rag/test_index_skip_state_from_store.py`: new tests and their helpers.
- `openspec/specs/rag-index/spec.md`: the requirements that the change adds at archive.
- No new dependency, no deleted internal code, and no change to a command, an option or a message. The change fits one pull request.

## Feasibility

**Premise verdict:** holds

The premise is confirmed against this checkout on 2026-12-25. The chunker of `main` at `c37e41322` chunks `src/devops_cli/roadmap/project_review/assets/ui/devops-ui.iife.js` into `7088` chunks with `46` distinct ids and `46` distinct line ranges, in 156.7 s; `TreeSitterEngine.parse_code` on the same file gives `1624` symbols over `48` line ranges. `git check-attr linguist-vendored -- src/devops_cli/roadmap/project_review/assets/ui/devops-ui.iife.js` prints `linguist-vendored: unspecified`, and `ls -l` shows 376,627 bytes. `src/devops_cli/ai/rag/chunker.py:489-515` makes one chunk for each symbol on the full lines of that symbol, `:701` calls `_generate_id` with no `part` for each piece of an over-limit chunk, and `_append_sub_window` (`:95` and `:101`) gives every piece of one long line the same start and end line. So the fault is in this project's own chunker and not in a library. A trial of both repairs in memory on 2026-12-25 gives `21` chunks with `21` ids for the same file in 2.2 s of CPU time.

## Existing Tool Considered

The alternatives check of 2026-12-25 in the body of #11406 records the verdict `none` and names no open tool for the described chunk-id fault. The change repairs the project's own `SemanticChunker`, so it adopts no tool. The cost to build the fix and to keep it until a tool covers the need is about 10 to 20 thousand tokens and 30 to 60 minutes of agent time, as the Proposed design of the issue states. The change deletes no internal code.
