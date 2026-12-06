# Tasks

## 1. Behavior

- [x] 1.1 Write failing unit tests in `tests/commands/test_roadmap_split.py`, `tests/roadmap/stores/test_listing_snapshot.py`, and `tests/roadmap/stores/test_listing_shared.py`
  - Verification: `$ uv run pytest -n 0 -q tests/commands/test_roadmap_split.py tests/roadmap/stores/test_listing_snapshot.py tests/roadmap/stores/test_listing_shared.py`
- [x] 1.2 Pass `listing=intake_listing()` in `roadmap_shared._open_store` and filter unknown keys via `decode_job_record` on `IssueRecord` in `src/devops_cli/roadmap/stores/store.py`
  - Verification: `$ uv run pytest -n 0 -q tests/commands/test_roadmap_split.py tests/roadmap/stores/test_listing_snapshot.py tests/roadmap/stores/test_listing_shared.py`

## 2. Checks

- [x] 2.1 Archive OpenSpec change, validate specs, verify docs check, and pass `make lint`
  - Verification: `$ uv run devops openspec archive 8449-roadmap-listing-snapshot && uv run devops openspec validate --all --strict && make lint`
