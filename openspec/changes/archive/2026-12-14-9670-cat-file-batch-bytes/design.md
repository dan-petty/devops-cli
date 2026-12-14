# Design: Read git cat-file --batch output as bytes

## Context

`git cat-file --batch` headers report exact byte lengths for each blob. Decoding stdout in text mode translates `\r\n` to `\n` and alters non-UTF-8 byte lengths, shifting `_parse_cat_file_batch` offsets into following headers.

## Decisions

1. Set `text=False` on `run_subprocess` in `_read_many_at` and forward `cast("bytes", proc.stdout)` directly to `_parse_cat_file_batch`, matching `src/devops_cli/roadmap/git_blob.py`.
2. Verify with a fail-first regression test containing both CRLF and non-UTF-8 blobs followed by another blob.
