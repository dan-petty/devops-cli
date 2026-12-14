# Tasks: #9209

## Implementation

- [x] 1.1 Add `clone_path`, `set_clone_path`, `_resolve_clone_ref`, and `_path_changed_at_from_clone` to `GitHubRoadmapStore` in `src/devops_cli/roadmap/stores/github_store.py`.
- [x] 1.2 Attach `source` to `GitHubRoadmapStore` in `_run_refine_adapter` (`src/devops_cli/roadmap/run.py`).

## Verification

- [x] 2.1 Add tests in `tests/roadmap/stores/test_github_store_path_changed_at.py`, run cited-path and round refine tests, and pass lint, mypy, and OpenSpec validation.
