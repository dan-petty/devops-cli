# Design

## Decisions

- **Bucket-root index alongside kind index**: Extend `rebuild_kind_indexes()` to call `rebuild_bucket_index()` by default (`update_bucket_index: bool = True`), while `sync_pending()` passes `update_bucket_index=False` per kind and calls `rebuild_bucket_index()` once per touched bucket with all newly written objects and active kinds.
- **Longest-prefix matching and populated-kind filtering**: Match non-index keys against `kinds_for_bucket(bucket)` ordered by descending prefix length so `project-review/version/` does not double-count under `project-review/`, and include only kinds with an index present (listed or just rebuilt) and at least one object so the root page contains no dead links.

## Rejected alternatives

- **Add a new `devops store reindex` CLI subcommand**: Rejected because `openspec/specs/content-store/spec.md` specifies the seven store subcommands and automatic bucket-root updates on `publish` and `sync` keep indexes current with no manual step.
- **List every registered kind in the bucket unconditionally**: Rejected because unpopulated prefixes have no `<prefix>index.html` yet and would produce broken links on the root page.
