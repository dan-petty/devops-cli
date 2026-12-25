# Design

## Context

`_chunk_tree_sitter_symbols` (`src/devops_cli/ai/rag/chunker.py:463-538`) makes one chunk for each symbol that the tree-sitter engine finds, and its text is the full lines of that symbol (`:494-495`). A minified line holds many symbols, so many chunks repeat the same lines and get the same id, because `_generate_id` (`:900-912`) reads the file, the project and the line range only. `_split_large_chunk` (`:691-715`) splits a chunk that is over the token limit, and `_append_sub_window` (`:95`, `:101`) gives each piece of one long line the line range of that line. The call of `_generate_id` at `:701` passes no `part`, so those pieces also share one id. `_emit_window_slice` (`:736-751`) of the line-window chunker already counts a `part` for each line range.

Tree-sitter symbols nest. An outer function can span lines 1 to 6 and hold a nested function on lines 2 to 4. Grouping only by exact line range then makes a second chunk for the nested function. A split piece of the outer chunk can hold lines 2 to 4 too, and then have the same text and the same id. Two symbols can also share one line and not hold each other: in minified code one function ends on the line on which the next function starts. When that line is over the token limit, both chunks split it into the same pieces.

The store keeps one point for each id, and `_read_stored_files` (`src/devops_cli/ai/rag/indexer.py:540`) counts a file complete only when its points equal its chunks, so the file is embedded again at each run. See `proposal.md` for the measurement and the motivation.

## Goals / Non-Goals

**Goals:**

- One chunk for each joined line range, with the names of all its symbols, including nested symbols. No two of these chunks share a line.
- One id for each chunk of a file, also for the pieces of one over-limit line.
- The second run with an empty cache folder embeds no chunk of a file whose symbols share a line.
- `devops ai rag index` leaves the built UI bundle out of the index.
- Tests in `tests/ai/rag/test_semantic_chunking.py` and `tests/ai/rag/test_index_skip_state_from_store.py` prove each of these.

**Non-Goals:**

- Change the Python AST chunker (`_chunk_python`, `:396-461`), the YAML chunker, the Markdown chunker or the line-window chunker.
- Change the id form of a chunk that has one symbol and one line range: `_generate_id` keeps its input and its `part` rule.
- Change the read of the stored state, the embedding batch logic or the CronWorkflow schedule.
- Change the two other faults that the issue reports as not solved by this change: a dependency that is down or slow, and a slow read of the stored state.

## Decisions

### One chunk for each joined line range in the symbol chunker

Sort the line ranges `(span.line_start, min(len(lines), span.line_end))` of the symbols by their first line. Join each range that starts at or before the last line of the range before it, as the merge of overlapping intervals does. Make one chunk for each joined range, with the text of its lines and the names of all its symbols. The names of a symbol keep the form that `:499-501` gives today: `f"{parent_scope}.{name}"` first when `parent_scope` is set, then `name`, in the order of the parser. The joined ranges share no line.

Two ranges on two lines that follow each other stay apart: a range that ends on line 1 and a range that starts on line 2 share no line. So a file with one function on each line keeps its chunks and their ids.

`TreeSitterEngine.parse_code` on `src/devops_cli/roadmap/project_review/assets/ui/devops-ui.iife.js` in this checkout gives `1624` symbols on `48` line ranges, and `chunk_file` gives `7088` chunks with `46` ids in 156.7 s. A trial of this rule with the `part` of the next decision gives `21` chunks with `21` ids in 2.2 s of CPU time. The trial of the issue, which joins only equal ranges, gives 80 chunks with 46 ids.

### Pass a `part` for each piece of an over-limit chunk

`_split_large_chunk` counts a `part` for each `(start_line, end_line)` pair of its pieces and passes it to `_generate_id`, as `_emit_window_slice` does at `:736-741`. The chunks before the split share no line, and each piece keeps a line range inside the range of its chunk, so a piece can share its line range only with another piece of the same call. The count therefore gives each chunk of the file an id of its own. A piece that is the only one of its line range keeps `part=0` and therefore its current id; the later pieces of one long line get `part=1, 2, ...`.

The two repairs need each other on a minified file: its longest line is 147,685 characters, well over the token limit, so `_split_large_chunk` splits the chunk of that line into pieces with one line range.

### Mark `assets/ui/*.js` as `linguist-vendored`

`_SKIPPED_ATTRIBUTES` (`src/devops_cli/ai/rag/indexer.py:69`) holds `linguist-vendored`, and `collect_files` (`:1088`) reads it with one `git check-attr` call, so a new line in `.gitattributes` needs no code. Add `src/devops_cli/roadmap/project_review/assets/ui/*.js linguist-vendored` beside the other vendored entries of `.gitattributes`. The bundle is a build output of this repository and not the data of a third party, so the comment above these entries, the comment of `_SKIPPED_ATTRIBUTES` and the rule in `rag_context_indexing.md` name a built bundle too.

The set that the line matches holds one tracked file: `git ls-files 'src/devops_cli/roadmap/project_review/assets/ui/*.js'` prints `src/devops_cli/roadmap/project_review/assets/ui/devops-ui.iife.js` alone. That file is the minified build output that nobody searches.

The existing line `src/devops_cli/roadmap/project_review/assets/ui/* linguist-generated=true` stays. Git keeps one value for each attribute, so the file stays `linguist-generated` for `devops roadmap review` (`src/devops_cli/roadmap/project_review/git_read.py:28`) and becomes `linguist-vendored` for the indexer. `git check-attr linguist-vendored linguist-generated -- src/devops_cli/roadmap/project_review/assets/ui/devops-ui.iife.js` prints `linguist-generated: true` and `linguist-vendored: set` after the change.

## Rejected alternatives

- **Keep one chunk for each symbol and give each one a `part`.** The file would still give 7,088 chunks and 7,088 embeds, and the chunker spends 156.7 s of wall time on it in this checkout; the issue measures a median scan of 180 s of the 282 s run. The repeated text is the cost that the fix removes.
- **Group the symbols by their outermost line range.** A symbol inside another one then makes no chunk of its own, but two functions that only share one line still give two chunks. A trial gives 51 chunks with 43 ids for the UI bundle, so its file never counts as complete, and the same fault stays in a minified file of dan-petty/homelab.
- **Repair only the chunker ids and keep the UI bundle in the index.** The bundle would still be chunked, split and embedded at each commit that changes it: 21 chunks of 376,627 bytes with no search value. The issue says that the file is a build output that nobody searches.
- **Repair only `.gitattributes`.** It leaves the fault in each other repository, and the issue reports a file of the same kind in dan-petty/homelab. `chunker.py` is the owner of the duplicate ids.
- **Mark `assets/ui/*`, both the CSS and the JS, as vendored.** Each chunk of the CSS has an id of its own today, because the file goes through the line-window chunker that already passes a `part`. It is complete after one embed and re-embedded only when it changes, so the `assets/ui/*.js` set that the issue names is enough.
- **Write a test that asserts the attribute line of `.gitattributes`.** A test never asserts a value of a manifest or a config file; the proof is the `git check-attr` command.

## Risks / Trade-offs

- A nested symbol, such as a method of a class or a function inside a function, no longer has a chunk of its own. A search hit gives the whole outer symbol, and its `symbol_names` hold the name of the nested one. In this repository three files of the terminal UI (`chartRenderer.ts`, `main.ts` and `theme.ts`) lose five such chunks. The points of a file that does not change stay as they are until its next change.
- The chunk of a minified line can hold many symbol names, and `retriever.py:527` writes all of them in the context of a hit. The UI bundle, the largest case, is no longer in the index.
- The first run that indexes a repository after the change deletes and embeds the points of each file whose ids were duplicates, because the store holds fewer points than the chunks of that file. That run is a single re-embed of those files.
- The points that the duplicates overwrote come back, so the search finds the symbols that it could not find before.

## Open Questions

None.
