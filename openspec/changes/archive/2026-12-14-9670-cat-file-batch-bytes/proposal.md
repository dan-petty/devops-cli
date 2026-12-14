# Read git cat-file --batch output as bytes in adr_path_history

## Why

`_read_many_at` in `src/devops_cli/docs/adr_path_history.py` invoked `git cat-file --batch` with `text=True` and re-encoded `proc.stdout` to UTF-8, which converts CRLF line endings to LF and replaces invalid UTF-8 bytes so byte-length offsets drift for subsequent blobs (#9670).

## What Changes

- Pass `text=False` to `run_subprocess` in `_read_many_at` and pass raw `bytes` stdout directly to `_parse_cat_file_batch`.
- Add a regression test in `tests/docs/test_docs_adr_path_history.py` covering a CRLF blob, a non-UTF-8 blob, and a following blob in the same batch.

## Existing Tool Considered

Uses the existing `git cat-file --batch` invocation and `run_subprocess(..., text=False)` pattern already used by `src/devops_cli/roadmap/git_blob.py` (#9476).

## Impact

- `src/devops_cli/docs/adr_path_history.py`
- `tests/docs/test_docs_adr_path_history.py`
- `openspec/specs/adr-records/spec.md`
