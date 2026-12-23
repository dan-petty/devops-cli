# Tasks

## 1. Behavior

- [x] 1.1 Write the tests of the two commands and see them fail on the base
  - Verification: `$ uv run pytest tests/commands/test_roadmap_sweep_snapshot.py -q`
- [x] 1.2 Give the two stores a snapshot, and give the metrics row the state directory
  - Verification: `$ uv run pytest tests/commands/test_roadmap_sweep_snapshot.py tests/roadmap/test_roadmap_sweep.py -q`
- [x] 1.3 Save the held snapshot when a record is dropped
  - Verification: `$ uv run pytest tests/roadmap/stores/test_roadmap_github_store_issue_answer.py -q`
- [x] 1.4 Drop the held items that left the repository, and accept a name that starts with a dot
  - Verification: `$ uv run pytest tests/commands/test_roadmap_sweep_snapshot.py -q`

## 2. Documents

- [x] 2.1 Name the two files and their writers in `docs/CLUSTER.md`
  - Verification: `$ uv run devops docs check`
