# Design

## Context

See proposal.md - Why. `refine_one_item` makes one `BlobReader` at `src/devops_cli/roadmap/refine/refine.py:5957` and gives it to `_validate_and_investigate` at `:6078`, but `collect_context` at `:5964` makes its own reader for cited files at `:1201` and calls `read_blob` for each spec at `:1385`, ADR at `:1432`, `AGENTS.md` at `:1457` and `CONTEXT.md` at `:1464`. `_review_proposal` calls `_collect_adr_index` at `:5704`, `_hook_stages` calls `read_blob` at `:2584`, and `refine_judge.judge` calls `_collect_adr_index` when `adr_index` is None at `src/devops_cli/roadmap/refine/refine_judge.py:293-295`.

## Goals / Non-Goals

**Goals:**

- One `BlobReader` for the whole refine item, with at most one `git cat-file --batch` process for each different file.
- One batch read for each group of context paths, including the ADR files.

**Non-Goals:**

- Raise `max_bytes_per_trace` or change the homelab Tempo values.
- Add a Collector filter or drop spans.
- Change the batch parse or the cache of `BlobReader`.
- Change the context text or the source check result.

## Decisions

### Decision 1: One reader from `refine_one_item` through every item read

`refine_one_item` keeps `files = BlobReader(source, sha)` at `:5957`. It passes `files` to `collect_context` at `:5964`, `_validate_and_investigate` at `:6078`, both `_handle_cannot_build` calls at `:6032` and `:6081`, `_review_proposal` at `:6162`, and `_hook_stages` at `:6108`. Each helper takes `files: BlobReader | None = None` and makes one only when the caller gives none, as `validate_proposal` does at `:2371` and `:2390`. A test or another caller thus keeps its arguments.

### Decision 2: Prefetch each group of context paths in one batch

`collect_context` takes `files` and reads through it:

- `AGENTS.md` and `CONTEXT.md` in one `prefetch([CONST_AGENTS_MD_FILENAME, "CONTEXT.md"])`.
- `_collect_adr_index` collects the ADR paths from `git ls-tree`, calls `files.prefetch(adr_paths)` once, and then reads each path from the cache.
- `_collect_cited_files` prefetches the cited paths of the body once, then slices each content to its line range and stops at 10 found files as today.
- `_collect_spec_requirements` prefetches the spec paths of the capabilities it found once, then reads each from the cache.

The source check calls `files.prefetch(_cited_paths_of(proposal, resolved))` at `:2391`, which finds the cited files in the cache when the context collection read them, so it starts no process for those files.

### Decision 3: The review and the hook-stage check share the item reader

`_collect_adr_index(source, sha, files=None)` keeps its two existing direct callers working: `_review_proposal` passes the item reader, and `refine_judge.judge` takes `files: BlobReader | None = None` and passes it to `_collect_adr_index` at `refine_judge.py:295`. `_hook_stages(source, sha, files=None)` reads `.pre-commit-config.yaml` through the reader. Thus a full refine item reads each ADR, spec, cited file, rules file and hook config at most once.

## Rejected alternatives

- **Raise `max_bytes_per_trace` in dan-petty/homelab.** #9266 closed as completed rejected this because a search of a large trace took Tempo past its 3Gi memory limit (`openspec/changes/archive/2026-12-10-9266-telemetry-trace-per-row/design.md`, "Raise max_bytes_per_trace"). The trace size also grows with the item.
- **Add a Collector filter for `subprocess.*` spans.** #9266 closed as completed makes it a later step only when an item trace stays above 1 MB after the code fix. The context batch read removes the direct cause in this repository at `src/devops_cli/roadmap/refine/refine.py:1432`.
- **Cache at module level or with `functools.lru_cache`.** A module cache keeps blobs across the items of a round and hides the read from the caller, which cannot prefetch or count it. `BlobReader` already keeps results by path for one item at `src/devops_cli/roadmap/git_blob.py:39`.
- **Keep one reader for the source check and another for the context.** A cited file then costs two processes, one in each step, and the item trace keeps the duplicate `subprocess.git` span that #9476 closed as completed removed from the source check at `src/devops_cli/roadmap/refine/refine.py:1201`.

## Risks / Trade-offs

- **Prefetch reads a cited path that the context collection would not reach after 10 found files.** Mitigation: the cited paths of the body are bounded by the body text, and the loop still stops at 10 found files for the context text.
- **A missing spec or ADR path maps to no content.** Mitigation: `BlobReader` keeps `None` for a path that the sha lacks at `src/devops_cli/roadmap/git_blob.py:54`, as `read_blob` returns `None` today.
- **A direct caller of `_collect_adr_index` or `_hook_stages` gives no reader.** Mitigation: each helper makes its own reader when `files` is None, so existing tests and `refine_judge.judge` keep their arguments.

## Open Questions

None.
