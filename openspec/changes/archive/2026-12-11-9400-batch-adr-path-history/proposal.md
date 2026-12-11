# Proposal: Batch Git reads in `adr-path-history`

## Why

The `adr-path-history` pre-commit hook runs with a 10 s limit (`timeout 10`). On any commit that deletes a file (including every OpenSpec archive commit), `adr_path_history_problems()` calls `git show :<path>` once for each ADR file in `docs/adr/` (66 separate Git subprocesses, taking 6.12 s for blob reads alone and 9.92–20.80 s total). That exceeds the 10 s limit and blocks commits without `--no-verify`.

## What Changes

- Replace the per-ADR `_read_at` loop in `src/devops_cli/docs/adr_path_history.py` with `_read_many_at` backed by one `git cat-file --batch` subprocess per revision and `_parse_cat_file_batch` to decode batch records.
- Add unit tests in `tests/docs/test_docs_adr_path_history.py` that check batch read count, missing blobs, and malformed batch output.

## Capabilities

### Modified Capabilities
- `adr-records`: `adr-path-history` reads all ADR blobs for a revision in one `git cat-file --batch` subprocess instead of one `git show` subprocess per ADR.

## Impact

- Affected code: `src/devops_cli/docs/adr_path_history.py`, `tests/docs/test_docs_adr_path_history.py`.
- No new dependencies; uses built-in `git cat-file --batch`.
