## Design Decisions

- Reuse `tracked_tree_from_files`, `inline_code_spans`, and `missing_path_for_span` from `src/devops_cli/docs/path_collector.py`.
- Compare `HEAD` against the index when neither `--base` nor `GITHUB_BASE_REF` is set, and `<merge-base>..HEAD` when `--base` or `GITHUB_BASE_REF` is set.
- Skip fast when `git diff --no-renames --diff-filter=D` finds no deleted or renamed files.
- Union `base_tree.top_entries` and `base_tree.known_extensions` into the post-change tree lookup so deleting the last file of a directory or extension still flags broken code-span paths that existed at base.
- Filter exclusively to `status: accepted` ADRs and inspect only lines added under `## Status History` (ignoring edits outside `Status History`).
