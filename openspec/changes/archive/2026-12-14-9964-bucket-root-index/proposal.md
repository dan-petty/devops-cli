# Proposal: #9964

## Why

`devops store publish` and `devops store sync` write `index.html` and `index.json` only under each content-kind prefix (such as `windows/index.html`) and write no root `index.html` or `index.json` at the bucket root (#9964). Browsers opening `https://files.example.com/` receive `404 Not Found` even when objects exist under `windows/`.

## What Changes

- Add `bucket_index_keys()` and `kinds_for_bucket()` in `src/devops_cli/store/kinds.py`.
- Add `BucketKindEntry`, `render_bucket_index_json()`, `render_bucket_index_html()`, and `rebuild_bucket_index()` in `src/devops_cli/store/indexes.py`, called by `rebuild_kind_indexes()` so `publish` and `sync` write both `<prefix>index.{html,json}` and bucket-root `index.{html,json}` listing each populated kind of that bucket.
- Use longest-prefix matching so nested prefixes (`project-review/version/` vs `project-review/`) count separately, and merge lagging `ListObjectsV2` results with newly written objects.
- Update `sync_pending()` in `src/devops_cli/store/ops.py` to rebuild each touched bucket root once per sync, add the bucket-root index step in `src/devops_cli/store/store_plans.py`, and export the new helpers in `src/devops_cli/store/__init__.py`.
- Add unit and CLI tests in `tests/store/test_store_kinds_and_queue.py` and `tests/commands/test_store.py`.

This change fits in one pull request.

## Capabilities

- `content-store`: Write bucket-root `index.html` and `index.json` alongside kind root index pages during `publish` and `sync`.

## Impact

Browsers opening `https://files.example.com/` or `/private/` receive a bucket-root index linking each populated content kind with no dead links to empty prefixes, and dry-run plans reflect the bucket-root index update.

## Feasibility

Confirmed in `src/devops_cli/store/kinds.py`, `src/devops_cli/store/indexes.py`, and `src/devops_cli/store/ops.py`: `index_keys(spec)` writes only `f"{spec.prefix}index.html"` and `f"{spec.prefix}index.json"`, and `rebuild_kind_indexes()` writes no object at the bucket root. Verified with `pytest`, `ruff`, `mypy`, and `devops docs check`.

## Existing Tool Considered

Python's standard-library `html` and `json` modules (already used by `render_index_html()` and `render_index_json()` in `src/devops_cli/store/indexes.py`) cover escaped HTML and deterministic JSON rendering with zero new dependencies. No internal code is deleted.
