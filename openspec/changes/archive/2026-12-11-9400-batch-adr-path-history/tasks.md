# Tasks

## 1. Batch ADR blob reads with `git cat-file --batch`

- [x] 1.1 Replace per-ADR `_read_at` calls in `src/devops_cli/docs/adr_path_history.py` with `_read_many_at` and `_parse_cat_file_batch`.
- [x] 1.2 Add unit tests in `tests/docs/test_docs_adr_path_history.py` covering single batch invocation per revision, missing blobs, and malformed batch output.
- [x] 1.3 Verify `timeout 10 env UV_MALWARE_CHECK=0 uv run --no-sync python -m devops_cli.docs.adr_path_history` exits 0 under 10 s on a file-deleting commit.
