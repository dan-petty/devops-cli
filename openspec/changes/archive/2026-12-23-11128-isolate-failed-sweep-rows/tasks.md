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

## 2. Behavior: one clone folder

- [x] 2.1 Write the tests of the sweep, the metrics job and the cleanup on one data folder, and see them fail
  - Verification: `$ uv run pytest tests/commands/test_roadmap_sweep_clone.py -q`
- [x] 2.2 Use `repo_clone_path` in the three places, and delete `sweep_clone_path`
  - Verification: `$ uv run pytest tests/commands/test_roadmap_sweep_clone.py tests/commands/test_roadmap_sweep_snapshot.py -q`
- [x] 2.3 Keep all data when `service.repos` names no repository
  - Verification: `$ uv run pytest tests/roadmap/test_absent_repo_cleanup.py -q`
- [x] 2.4 Name the missing folder in the process seam
  - Verification: `$ uv run pytest tests/core/test_process.py tests/github/test_github_metrics.py -q`
- [x] 2.5 Read the clone in the metrics job with no fetch
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_throttle_wait.py tests/roadmap/test_roadmap_inbox_requests.py -q`

## 3. Documents

- [x] 3.1 Record the clone path in the status history of ADR 0022, and correct the complete sweep in `docs/TELEMETRY.md` and `docs/CLUSTER.md`
  - Verification: `$ uv run devops docs check`
- [x] 3.2 Remove the requirement, the constant, the message and the document text of the retired lane clones
  - Verification: `$ ! git grep -nE 'RETIRED_CLONE_DIRNAMES|run_lane_state_unremoved|triage-clone' -- src docs`

## Workflow follow-up

- Pending an agent: for 7 days after the release, read the logs of each `roadmap-sweep` pod that ends with status 1. Each repository has a `Swept`, `Skipped` or failure line.
- Pending an agent: 1 hour after the release, query `devops_cli_project_commits` with the job label `roadmap-metrics`. Each repository with release tags has series.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
