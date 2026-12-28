# Tasks

## 1. Select open items from the open listing

Kind: behavior. Reads: `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/stores/github_store.py`, `tests/support/fakes/roadmap_store.py`, `tests/roadmap/stage/test_roadmap_stage_selection.py`. Changes: `tests/roadmap/stage/test_roadmap_stage_selection.py`, `src/devops_cli/roadmap/stage/stage.py`.

- [ ] 1.1 Write the failing test first in `tests/roadmap/stage/test_roadmap_stage_selection.py`. Import `StageFilter` and `named_items` from `devops_cli.roadmap.stage.stage`, and use the existing `store` fixture and `_seed` helper. Seed open and closed items with mixed priorities and issue numbers, including two open items of one priority and a closed item of a higher priority. Use `monkeypatch.setattr(store, "items", ...)` with a function that raises `AssertionError`, as in `tests/roadmap/test_roadmap_status_sync.py:753`. Call `named_items(store, StageFilter({}))` and assert that the returned numbers are the open items in `priority_order`: highest priority first, then lowest issue number. On the base the test fails because `_open_items` calls `store.items()`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_selection.py` (fails before 1.2, passes after)
- [ ] 1.2 Change `_open_items` in `src/devops_cli/roadmap/stage/stage.py` to return `sorted(store.open_items(), key=priority_order)`. Keep `named_items`, `unmatched_items` and `select_stageable` unchanged, and leave the other `store.items()` calls in `stage.py` unchanged because those paths need closed items. Do not change `RoadmapStore`, `GitHubRoadmapStore`, `priority_order`, `InMemoryRoadmapStore`, commands or messages.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_selection.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/stage/stage.py tests/roadmap/stage/test_roadmap_stage_selection.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/stage/stage.py`

## 2. Check the selection and its callers

Kind: other. Reads: `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/implement/implement.py`, `src/devops_cli/roadmap/explain.py`. Changes: none.

- [ ] 2.1 Run the stage selection, store tool-issues and explain tests.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_selection.py tests/roadmap/stage/test_roadmap_stage_queue.py tests/roadmap/stage/test_roadmap_stage_retry.py tests/roadmap/stage/test_roadmap_stage_job_entry.py tests/roadmap/stores/test_roadmap_store_tool_issues.py tests/roadmap/test_roadmap_explain.py tests/roadmap/test_roadmap_explain_command.py`
- [ ] 2.2 Prove that the change folder validates.
  - Verification: `$ uv run devops openspec validate 11959-convert-only-the-open-issues-in --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 11959-convert-only-the-open-issues-in` after every task is ticked and the checks pass.
- Pending an agent: after the release that holds this change is deployed, run `uv run python -m cProfile -o explain.prof .venv/bin/devops roadmap explain 8396` and read the calls with `uv run python -c 'import pstats; pstats.Stats("explain.prof").print_stats("github_store.py")'`. Post in one comment on #11959 that the `items` method of `github_store.py` shows 2 calls, not 5.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
