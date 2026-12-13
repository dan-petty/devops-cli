# Design

## Context

See `proposal.md` - Why. The Service runs each due row in a `service.row <name>` span, the root of a trace of its own with one link to the round span (`src/devops_cli/roadmap/run.py:2342-2353`). Since #9266 the refine row also runs each item in a `service.item refine` span, the root of a trace of its own with one link to the row span (`src/devops_cli/roadmap/refine/refine.py:6595-6617`, `src/devops_cli/roadmap/work_span.py:34-51`). The alternatives row has no such span: `plan_alternatives` loops over `selection.selected` at `src/devops_cli/roadmap/alternatives.py:2069` and gives each item only `attempt_context` (`:1986-1990`).

The source check of a refine item reads a cited file with `git cat-file -t` and then `git show` (`src/devops_cli/roadmap/refine/refine.py:1110-1114`), and keeps no result. `_is_valid_source` (`:2029-2047`) calls it for each source of each key question and of each resolved answer (`:2118`, `:2123`, `:2152`), and `_fetch_cited_body_urls` calls it again for the fact answers (`:5365`). `_read_git_file` has 7 call sites in all (`:1152`, `:1334`, `:1381`, `:1406`, `:1413`, `:2039`, `:2478`).

## Goals / Non-Goals

**Goals:**

- Each alternatives item runs in a trace of its own that links to the row span, and the row trace holds no item span.
- The source check of one refine item starts at most one git process for each different cited file.
- A cited path that the sha lacks, or that is not a blob, stays invalid.

**Non-Goals:**

- Change the trace of a row, of a round, or of another row that loops over items.
- Read the context of an item (`AGENTS.md`, `CONTEXT.md`, the specs, the ADRs) through the cache of the source check.
- Drop a span in the Collector: that edits the homelab values file of dan-petty/homelab#1325.
- Add a metric or a setting.

## Decisions

### Decision 1: One helper for the item span of both lanes

`src/devops_cli/roadmap/item_trace.py` holds `item_span(lane, repo, number, *, own_trace)` and `end_item_span(span, error)`, moved from `refine.py:6595-6617` with the lane name as a parameter. `item_span` returns `contextlib.nullcontext()` when `own_trace` is false, and else a `work_span("service.item <lane>", {"service.repo": repo, "service.row": lane, "service.item": number})`. `end_item_span` sets `service.result` to `success`, or to `error` with the status `ERROR` and the error class. Both rows use one code path for the trace and the link, and neither imports the private code of the other. The module sits next to `work_span.py`, which it uses.

### Decision 2: Only the row of the Service gives `item_traces`

`plan_alternatives` takes `item_traces: bool = False`, as `plan_refine` does (`refine.py:6414`, whose row gives `True` at `src/devops_cli/roadmap/run.py:888`), and only `_run_alternatives_adapter` (`src/devops_cli/roadmap/run.py:1078-1101`) gives `True`. A run of the command line, and a dry run, keep the work of each item in the trace of the command, as the refine command does (`tests/roadmap/refine/test_roadmap_refine_round.py:226-241`). The row of the Service is the one that Tempo refuses, and the trace of a command line holds one command.

### Decision 3: A failed check ends the item span with an error

`_settled` returns a `Check` or a `CheckFailure` (`alternatives.py:1978-1995`). The item span of a `Check` ends with `success`. The item span of a `CheckFailure` ends with `error` and the class of the failure, which is `CheckFailure.error_class`. An exception that `_settled` raises sets the result through `work_span` and leaves the span (`work_span.py:43-51`). An item that is no issue of the repository now returns `None` and ends its span with `success`, as a refine item that the round leaves out does (`refine.py:6580-6582`). The loop keeps the append of a `Check` to `checks` and of a `CheckFailure` to `failures` (`alternatives.py:2085-2088`).

### Decision 4: One batch read and one cache for the cited files of an item

`src/devops_cli/roadmap/git_blob.py` holds `read_blob(root, sha, path)` for a single file and `BlobReader(root, sha)` for one item:

- `BlobReader.read(path)` returns the content of the file at the sha, or None. It gives a cached value without a process, and else reads the path in one `git cat-file --batch` process.
- `BlobReader.prefetch(paths)` reads the paths that the cache does not hold in one `git cat-file --batch` process.
- The cache is a dict by path, and it keeps None as the result of a path that the sha lacks.

`validate_proposal` prefetches the paths of the sources of `proposal.key_questions` and of `resolved.answers` in one process, so the first read of a cited file costs no process. A path outside that set, such as a source of the proposal that the investigation returns, costs one process, and the next read of it costs none. `read_blob` gives the context collectors of `refine.py` one process for each file in place of the 2 of `_read_git_file`. The `git_repo` fixture answers the batch from the `stdin` of the call (`tests/support/roadmap_refine.py:138-147`, `tests/support/fakes/git.py:77-83`), so the refine tests over it keep the content of their cited files.

### Decision 5: The reader belongs to the validation of one item

`refine_one_item` makes one `BlobReader` for the item. It gives the reader to `_validate_and_investigate`, which gives it to the 2 `_fetch_cited_body_urls` calls and the 2 `validate_proposal` calls, and to `_resolved_owner_decisions`, so no step of the item reads a file again. `_validate_and_investigate` makes its own reader when the caller gives none. The reader is a parameter of these functions:

- `validate_proposal(..., files: BlobReader | None = None)`: with none, it makes one for its own call, so a test or another caller keeps its arguments.
- `_is_valid_source(src, allowed_urls, files)`, `_valid_qa_sources(qa, res_entry, allowed_urls, files)`, `_synthesized_resolve_qas(..., allowed_urls, files, comments)` and `_verified_resolve_quote(entry, qa_sources, files, comments)`.
- `_fetch_cited_body_urls(proposal, body_pages, allowed_urls, files, *, attempted)` and `_resolved_owner_decisions(proposal, resolved, files, comments)`.
- `verify_resolve_quote` and `_path_source_holds_quote` in `src/devops_cli/roadmap/refine/refine_resolve.py` take `read_blob: Callable[[str], str | None]` in place of `read_git_file`, `source` and `sha`, which the reader already holds.

`_checkout_path` (`refine.py:1995-2005`) keeps `git cat-file -e`, because a block path may name a directory and the check of the tracked paths decides it (`_unknown_path_errors`, `:2414-2472`). The batch read covers the sources.

### Decision 6: A missing path, a tree and a git failure map to no content

The parse of the batch output follows the header rules of `_parse_cat_file_batch` (`src/devops_cli/docs/adr_path_history.py:82-107`): the header of each spec is `<sha> <type> <size>` or `<spec> missing`, and the content is the next `size` bytes. The parse reads bytes, not text. `run_subprocess` with `text=True` decodes the output with `errors="replace"` and with universal newlines (`src/devops_cli/core/process.py:1402-1403`), so the text of a CRLF file or of a blob that is not UTF-8 has not the byte length that the header gives, and every later entry of the batch shifts. The process therefore uses `run_subprocess([BIN_GIT, "-C", str(root), "cat-file", "--batch"], input=..., env={"GIT_TERMINAL_PROMPT": "0"}, text=False, quiet=True, timeout=_CAT_FILE_BATCH_TIMEOUT_SECONDS)` (15 s, in `git_blob.py`), as `refine_investigation.py:346-353` does for its git reads, and the parse slices `proc.stdout` by the header size and decodes each slice with `errors="replace"`. The header gives the type, so a tree maps to None as `cat-file -t` does today (`refine.py:1111-1113`). A non-zero exit and a `subprocess.TimeoutExpired` map each spec to None and log one warning, as `git_result` gives no content today (`:1046-1058`). The runner takes `input` as text and `Popen.communicate` needs bytes when `text=False`, so `ProcessRunner.run` encodes a `str` `input` to UTF-8 when `text` is False (the specs are paths, and `git cat-file` reads a path as bytes). A test fake keeps the `str` `input` as `stdin`, so the `git_repo` fixture reads the specs from it.

## Rejected alternatives

- **Keep one row trace and put fewer items in a row.** Trace `ef6ec0…` holds 1,106 spans and 1.48 MB for 7 items, and the row `1d638b…` holds 1,244 spans and 1.69 MB for 1 item (the issue's table). No row size keeps a trace of this work under 1,000,000 bytes.
- **Import the private `_item_span` of refine into alternatives.** It is private code of another job (`refine.py:6595`), and the alternatives job would depend on it.
- **Copy the span code into alternatives.** Two copies of the trace and link logic drift.
- **Keep `cat-file -t` and `show` and add only a cache.** Each different file then costs 2 git processes and 2 `subprocess.git` spans (`refine.py:1111-1114`), above the one process for each different file that the acceptance criteria of the issue ask.
- **A module-level cache or `functools.lru_cache` on the read.** It keeps the blobs of every item of a round in memory and hides the read from the caller, which cannot prefetch or count it.
- **Drop the OK and fast `subprocess.*` spans in the Collector.** #9266 named it as the next step, and the issue puts it out of scope: it edits the same homelab file as dan-petty/homelab#1325.
- **`dulwich`.** It is a new dependency, the alternatives check of the issue rejected it, and it gives no trace and no link. `git cat-file --batch` covers the reads.

## Risks / Trade-offs

- **A blob that is not UTF-8, or has CRLF line endings.** The batch output is read as bytes (`text=False`) and sliced by the size of the header, so a CRLF file or a binary blob before a valid file in the same batch cannot shift the entry of the valid file. Each slice is decoded with `errors="replace"`, so a blob that is not UTF-8 gives its text with replacement characters, as `git show` gives it today (`refine.py:1114`). The `_parse_cat_file_batch` of `docs/adr_path_history.py` receives text that `run_subprocess` has already decoded and has this shift (#9670).
- **The prefetch reads a file that a later step rejects.** The same files are read today, one by one, by the same validation.
- **A git failure rejects each source.** A source that the sha holds then gets a `(missing verified source)` question, as it does today when `cat-file -t` fails (`refine.py:1111-1113`).
- **A failed check of one item records an error while the row passes.** The span describes the item, and the row span holds the result of the row.

## Open Questions

None.
