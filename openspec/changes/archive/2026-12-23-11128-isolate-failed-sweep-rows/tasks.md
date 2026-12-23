# Tasks

## 1. Behavior: a failed part

- [x] 1.1 Write the tests of the two commands with a failed row, page and repository, and see them fail
  - Verification: `$ uv run pytest tests/commands/test_roadmap_sweep_failures.py -q`
- [x] 1.2 Let the run go on after a failed part, and end it at once for a refused identity and for Valkey
  - Verification: `$ uv run pytest tests/commands/test_roadmap_sweep_failures.py tests/roadmap/test_roadmap_sweep.py -q`
- [x] 1.3 Send no success time for a repository with a failed row
  - Verification: `$ uv run pytest tests/telemetry/test_roadmap_sweep_gauges.py -q`
- [x] 1.4 Let the two errors that end a run also end the loop over the items of a row
  - Verification: `$ uv run pytest tests/commands/test_roadmap_sweep_failures.py tests/roadmap/test_roadmap_open_row.py -q`
- [x] 1.5 Log the part that ends the run, and let the two errors leave the inbox read, the traffic read and the item age read of the metrics job
  - Verification: `$ uv run pytest tests/commands/test_roadmap_sweep_failures.py tests/roadmap/test_roadmap_run_metrics.py tests/github/test_github_metrics.py -q`

## 2. Documents

- [x] 2.1 Correct the text about the complete sweep in `docs/TELEMETRY.md` and `docs/CLUSTER.md`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: for 7 days after the release, read the logs of each `roadmap-sweep` pod that ends with status 1. Each repository has a `Swept`, `Skipped` or failure line.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
