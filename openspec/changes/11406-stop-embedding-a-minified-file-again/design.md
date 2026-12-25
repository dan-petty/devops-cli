# Design

## Context

`_chunk_tree_sitter_symbols` (`src/devops_cli/ai/rag/chunker.py:463-538`) makes one chunk for each symbol that the tree-sitter engine finds, and its text is the full lines of that symbol (`:494-495`). A minified line holds many symbols, so many chunks repeat the same lines and get the same id, because `_generate_id` (`:900-912`) reads the file, the project and the line range only. `_split_large_chunk` (`:691-715`) splits a chunk that is over the token limit, and `_append_sub_window` (`:95`, `:101`) gives each piece of one long line the line range of that line. The call of `_generate_id` at `:701` passes no `part`, so those pieces also share one id. `_emit_window_slice` (`:736-751`) of the line-window chunker already counts a `part` for each line range.

Tree-sitter symbols nest. An outer function can span lines 1 to 6 and hold a nested function on lines 2 to 4. Grouping only by exact line range then makes a second chunk for the nested function. A split piece of the outer chunk can hold lines 2 to 4 too, and then have the same text and the same id.

The store keeps one point for each id, and `_read_stored_files` (`src/devops_cli/ai/rag/indexer.py:540`) counts a file complete only when its points equal its chunks, so the file is embedded again at each run. See `proposal.md` for the measurement and the motivation.

## Goals / Non-Goals

**Goals:**

- One chunk for each outermost line range that holds a symbol, with the names of all its symbols, including nested symbols.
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

### One chunk for each outermost line range in the symbol chunker

Keep only the outermost symbols: a symbol whose line range lies inside another symbol's line range adds its name to the group of that outer symbol and makes no group of its own. Group the outermost symbols by the pair `(span.line_start, min(len(lines), span.line_end))` in a dict, in the order of first appearance, and make one chunk for each group with the text of its lines and the names of all its symbols. The names of a symbol keep the form that `:499-501` gives today: `f"{parent_scope}.{name}"` first when `parent_scope` is set, then `name`, in the order of the parser. The groups have disjoint line ranges.

`TreeSitterEngine.parse_code` on `src/devops_cli/roadmap/project_review/assets/ui/devops-ui.iife.js` in this checkout gives `1624` symbols on `48` line ranges. `_chunk_tree_sitter_symbols` alone gives `1624` chunks on those `48` ranges for that file, and `chunk_file` gives `7088` chunks on `46` distinct ranges in 156.7 s, because `_split_large_chunk` gives the pieces of an over-limit range their own line ranges. One chunk for each of the `48` ranges replaces the `1624` chunks before the split, and the split then gives 80 pieces as the trial in the issue reports.

The group keeps the order of first appearance, which is the symbol order of the parser, so a file with one symbol on each line keeps its current chunk order and its current ids.

### Pass a `part` for each piece of an over-limit chunk

`_split_large_chunk` counts a `part` for each `(start_line, end_line)` pair of its pieces and passes it to `_generate_id`, as `_emit_window_slice` does at `:736-741`. The groups before the split have disjoint line ranges, and each piece keeps a line range inside the range of its group, so a piece can share its line range only with another piece of the same call. The count therefore gives each chunk of a line range an id of its own. A piece that is the only one of its line range keeps `part=0` and therefore its current id; the later pieces of one long line get `part=1, 2, ...`.

The two repairs need each other on a minified file: one chunk for each line range gives 48 chunks, and the longest line of the file is 147,685 characters, well over the token limit, so `_split_large_chunk` splits some of them. The trial in the issue reports 80 pieces with 46 ids for that file, and the second repair gives each of the 80 pieces an id of its own.

### Mark `assets/ui/*.js` as `linguist-vendored`

`_SKIPPED_ATTRIBUTES` (`src/devops_cli/ai/rag/indexer.py:69`) holds `linguist-vendored`, and `collect_files` (`:247`) reads it with one `git check-attr` call, so a new line in `.gitattributes` needs no code. Add `src/devops_cli/roadmap/project_review/assets/ui/*.js linguist-vendored` beside the other vendored entries of `.gitattributes`.

The set that the line matches holds one tracked file: `git ls-files 'src/devops_cli/roadmap/project_review/assets/ui/*.js'` prints `src/devops_cli/roadmap/project_review/assets/ui/devops-ui.iife.js` alone. That file is the minified build output that nobody searches.

The existing line `src/devops_cli/roadmap/project_review/assets/ui/* linguist-generated=true` stays. Git keeps one value for each attribute, so the file stays `linguist-generated` for `devops roadmap review` (`src/devops_cli/roadmap/project_review/git_read.py:28`) and becomes `linguist-vendored` for the indexer. `git check-attr linguist-vendored linguist-generated -- src/devops_cli/roadmap/project_review/assets/ui/devops-ui.iife.js` prints `linguist-generated: true` and `linguist-vendored: set` after the change.

## Rejected alternatives

- **Keep one chunk for each symbol and give each one a `part`.** The file would still give 7,088 chunks and 7,088 embeds, and the chunker spends 156.7 s of wall time on it in this checkout; the issue measures a median scan of 180 s of the 282 s run. The repeated text is the cost that the fix removes.
- **Repair only the chunker ids and keep the UI bundle in the index.** The bundle would still be chunked, split and embedded at each commit that changes it: 80 chunks of 376,627 bytes with no search value. The issue says that the file is a build output that nobody searches.
- **Repair only `.gitattributes`.** It leaves the fault in each other repository, and the issue reports a file of the same kind in dan-petty/homelab. `chunker.py` is the owner of the duplicate ids.
- **Mark `assets/ui/*`, both the CSS and the JS, as vendored.** The CSS gives `12` chunks with `12` distinct ids in this checkout, because it goes through the line-window chunker that already passes a `part`. It is complete after one embed and re-embedded only when it changes, so the `assets/ui/*.js` set that the issue names is enough.
- **Write a test that asserts the attribute line of `.gitattributes`.** A test never asserts a value of a manifest or a config file; the proof is the `git check-attr` command.

## Risks / Trade-offs

- A search hit inside the bundle now names the line range and each symbol of that range, and its text is one piece of that line. A reader of the hit reads the symbol names of the chunk to find the code.
- The first run that indexes a repository after the change deletes and embeds the points of each file whose ids were duplicates, because the store holds fewer points than the chunks of that file. That run is a single re-embed of those files.
- The points that the duplicates overwrote come back, so the search finds the symbols that it could not find before.

## Open Questions

None.
