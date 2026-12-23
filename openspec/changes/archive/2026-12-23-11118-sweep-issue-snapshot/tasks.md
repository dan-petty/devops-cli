# Tasks

## 1. Behavior

- [x] 1.1 Write the tests of the two commands and see them fail
  - Verification: `$ uv run pytest tests/commands/test_roadmap_sweep_snapshot.py -q`
- [x] 1.2 Give the two stores a snapshot, and give the metrics row the state directory
  - Verification: `$ uv run pytest tests/commands/test_roadmap_sweep_snapshot.py tests/roadmap/test_roadmap_sweep.py -q`
- [x] 1.3 Read the open issues in the incremental listing, and take out the open issues that left
  - Verification: `$ uv run pytest tests/roadmap/stores/test_listing_snapshot.py tests/commands/test_roadmap_sweep_snapshot.py -q`
- [x] 1.4 Accept a repository name that starts with a dot
  - Verification: `$ uv run pytest tests/commands/test_roadmap_sweep_snapshot.py tests/roadmap/test_roadmap_run_checkout.py -q`

## 2. Documents

- [x] 2.1 Describe the two reads and the files in `docs/roadmap/intake.md` and `docs/CLUSTER.md`
  - Verification: `$ uv run devops docs check`
