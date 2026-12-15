## Why

A Service write of an issue body reads the issue (`GET`) and then replaces the whole body (`PATCH`). GitHub ignores `If-Match` on issue `PATCH`, so a person or agent edit that lands between `GET` and `PATCH` is silently overwritten and not counted in `ROADMAP_RECORD_LOST_EDIT_TOTAL` (#9783).

## What Changes

- Add GraphQL `userContentEdits(first: 3)` query (`body_edits_args`), `_BodyEditPayload`, `_find_lost_body_edit`, and `_recover_lost_body_edit` in `src/devops_cli/roadmap/stores/github_store.py`.
- After every body `PATCH` in `GitHubRoadmapStore._edit_issue`, inspect the newest body edits (ordered newest-first by GitHub GraphQL) to detect any edit that modified text outside the record block between the store's `GET` and `PATCH`, excluding the store's own `PATCH` edit and leaving record-only interleaving to `#4555`.
- On a detected lost edit, increment `ROADMAP_RECORD_LOST_EDIT_TOTAL`; for a record write (`text is None`), merge the record changes onto the recovered body and write once more; for a `text=` write (`write_issue_body` or `set_marks(body=...)`) or a second loss in one write, raise `RoadmapItemChangedError` without sending a third `PATCH`.
- Update the module docstring of `github_store.py` to document `userContentEdits` and `ROADMAP_RECORD_LOST_EDIT_TOTAL`.
- Extend `GitHubFake` in `tests/support/fakes/github_repository.py` to record `userContentEdits` and add `person_edit`, plus unit tests in `tests/roadmap/stores/test_roadmap_github_store_record_writes.py`.

## Capabilities

### Modified Capabilities
- `roadmap-record-repair`: Detect and recover a concurrent person body edit between `GET` and `PATCH` via `userContentEdits`, count lost edits, refuse `text=` writes on loss, and stop after a second loss.

## Impact

- `src/devops_cli/roadmap/stores/github_store.py`
- `tests/support/fakes/github_repository.py`
- `tests/roadmap/stores/test_roadmap_github_store_record_writes.py`
- `tests/roadmap/stores/test_roadmap_store_body_with_marks.py`
