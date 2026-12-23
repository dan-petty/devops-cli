# Proposal

## Why

Issue #10947 reports the warning alert `TempoDiscardedSpansHigh` on 2026-12-21: Tempo discarded 16.64% of the spans that it received because the traces were larger than `max_bytes_per_trace`. The earlier changes #9266 closed as completed and #9476 closed as completed gave each refine item its own trace and made the source check read each cited file once. A refine item trace still grows with the item.

Cause: The context collection of a refine item reads each ADR, each spec, `AGENTS.md` and `CONTEXT.md` in its own `git cat-file --batch` process, and it makes a second `BlobReader` for cited files, so one refine item trace holds a `subprocess.git` span for each of those processes and goes past the Tempo trace size limit.

## What Changes

- `refine_one_item` keeps one `BlobReader` for the whole item and gives it to the context collection, the source check, the review of the ADR index and the hook-stage read. No step makes a second reader for the item.
- `collect_context` takes the item reader and prefetches each group of context paths in one `git cat-file --batch` process: `AGENTS.md` and `CONTEXT.md`, the ADR files, the spec files, and the cited files. The source check then starts no new process for a cited file that the context collection read.
- `_collect_adr_index`, `_collect_spec_requirements`, `_collect_cited_files` and `_hook_stages` read through the reader. `_review_proposal`, `_handle_cannot_build` and `refine_judge.judge` pass the reader, or make one when a caller gives none.
- A person who reads a refine item trace sees fewer `subprocess.git` spans, so the change alters observable telemetry and carries a spec delta for `roadmap-refine/context`.
- The change adds no dependency, no setting and no manifest edit. `max_bytes_per_trace` stays at its current value.
- This change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-refine/context`: two ADDED requirements, for one blob reader across the context collection and source check of a refine item, and for one batch read of the ADR files in the context collection.

## Impact

- Code: `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/refine/refine_judge.py`.
- Tests: `tests/roadmap/refine/test_roadmap_refine_item_reads.py` (new).
- No document, dependency, manifest or setting changes.

## Feasibility

**Premise verdict:** holds

- At the branch head `c41786fa2`, `refine_one_item` makes `files = BlobReader(source, sha)` at `src/devops_cli/roadmap/refine/refine.py:5957` and gives it only to `_validate_and_investigate` at `:6078`. `collect_context` at `:5964` makes its own reader for cited files at `:1201`, and calls the module-level `read_blob` for each spec at `:1385`, each ADR at `:1432`, `AGENTS.md` at `:1457` and `CONTEXT.md` at `:1464`.
- `read_blob` (`src/devops_cli/roadmap/git_blob.py:33`) calls `_read_paths` with one path, so each call starts one `git cat-file --batch` process. `BlobReader.prefetch` (`:54`) reads many paths in one process and keeps each result.
- `_review_proposal` calls `_collect_adr_index(source, sha)` at `:5704`, `_hook_stages` calls `read_blob` at `:2584`, and `refine_judge.judge` calls `_collect_adr_index` again when `adr_index` is None at `src/devops_cli/roadmap/refine/refine_judge.py:293-295`. All run in the same item trace.
- The alert of #10947 names `trace_too_large`. The repository gives the trace size limit as `max_bytes_per_trace` and the trace cause in `openspec/changes/archive/2026-12-13-9476-keep-refine-and-alternatives-item-traces/proposal.md` and `openspec/changes/archive/2026-12-10-9266-telemetry-trace-per-row/design.md`. No merged change names `TempoDiscardedSpansHigh`.
- `git --version` prints `git version 2.55.0`. A real `git cat-file --batch` run with `HEAD:README.md`, `HEAD:src` and `HEAD:nope.md` gives a `blob` header with the byte size for the file, a `tree` header for the directory and `HEAD:nope.md missing` for the absent path.

## Existing Tool Considered

`git cat-file --batch` is the open, maintained tool that reads many blobs in one process. `BlobReader` in `src/devops_cli/roadmap/git_blob.py` already uses it with a cache by path (#9476 closed as completed). The change adds no tool and no dependency. It changes only the callers in `src/devops_cli/roadmap/refine/refine.py` and `src/devops_cli/roadmap/refine/refine_judge.py` to share one `BlobReader` and to prefetch each group of context paths. It deletes no code. The cost is about 30 lines of caller changes, about 1,000 tokens and 30 minutes.
