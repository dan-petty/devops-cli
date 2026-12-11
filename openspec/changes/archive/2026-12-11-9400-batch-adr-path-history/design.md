# Design: Batch Git reads in `adr-path-history`

## Context

`adr_path_history_problems()` checks every accepted ADR when a commit deletes at least one path. Previously, `_read_at()` spawned one `git show` process per ADR file, creating ~66 subprocesses per revision checked.

## Goals / Non-Goals

- **Goals**:
  - Fetch all ADR blobs for a revision in a single `git cat-file --batch` call.
  - Keep exact parity for accepted ADRs with broken paths, updated `## Status History` entries, and missing blobs.
- **Non-Goals**:
  - Changing ADR validation rules or hook timeout limits.

## Decisions

### Decision: Use `git cat-file --batch`

Send one `<spec>\n` line per ADR path on stdin to `git cat-file --batch` and parse each `<oid> <type> <size>\n<bytes>\n` or `<spec> missing\n` response in `_parse_cat_file_batch`. `git cat-file --batch` is built into Git, needs no dependency, and cuts blob reads from 6.12 s to 0.084 s.

## Risks / Trade-offs

- **Risk**: Malformed or truncated stdout from `git cat-file --batch` could misalign the byte offset.
  - **Mitigation**: Validate the header field count, integer size, and buffer bounds in `_parse_cat_file_batch`, breaking cleanly on malformed output and covering all defensive branches with unit tests.
