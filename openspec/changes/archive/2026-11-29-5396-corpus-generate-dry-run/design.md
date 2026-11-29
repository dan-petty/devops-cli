# Design

## Decisions
- **Use `no-external-request` class on `corpus_generate`**: Matches local file-mutating commands like `review export-feedback` (#412) by previewing local target paths without sending requests or touching disk.
- **Show corpus folder and candidate files without creating directories**: Compute `corpus_dir`, manifest path `corpus.json`, and `files/<rel>` candidate targets via `_corpus_sources`, and print them with zero external requests (`External requests: 0`) via `render_request_plan(..., [], notes=...)`.
- **Delete dead plan builders**: Remove `plan_review_corpus_generate` and `_get_review_embedding_target` because `corpus_generate` was their sole caller.

## Rejected alternatives
- **Keep `request-plan` with empty list**: Rejected because `corpus_generate` makes no external request and belongs under `no-external-request`.
- **Print only output directory**: Rejected because previewing candidate target files shows what would be written locally.
