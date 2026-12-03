# Tasks

## 1. The open count decides the tracker

Reads: `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/stores/github_store.py`, `tests/roadmap/stores/test_roadmap_item_tracker.py`. Changes: the same files and `tests/support/fakes/github_repository.py`, `tests/support/fakes/roadmap_store.py`.

- [x] 1.1 Write the failing tests: an item with only closed sub-issues is no tracker, an item with one open and one closed sub-issue is a tracker, an item with `type/epic` and no sub-issue is a tracker, and a listing payload gives `sub_issues` as the total and `sub_issues_completed` as the closed count. Verify that `uv run pytest -n 4 tests/roadmap/stores/test_roadmap_item_tracker.py tests/roadmap/stores/test_roadmap_github_store_sub_issues.py` fails before the change
- [x] 1.2 Add `sub_issues_completed` to `IssueRecord`, `Item` and the listing model, and make `Item.is_tracker` test the open count. Verify that the tests of 1.1 pass, and that `uv run pytest -n 4 tests/roadmap/stage tests/roadmap/refine tests/roadmap/intake/test_roadmap_intake_sub_issues.py tests/roadmap/stores` passes

## 2. Documents

- [x] 2.1 Fix each sentence that the change makes wrong. Verify that `uv run devops docs check` passes
