# Tasks

## 1. Behavior: one clone folder

- [x] 1.1 Write the tests of the sweep, the metrics job and the cleanup on one data folder, and see them fail
  - Verification: `$ uv run pytest tests/commands/test_roadmap_sweep_clone.py -q`
- [x] 1.2 Use `repo_clone_path` in the three places, and delete `sweep_clone_path`
  - Verification: `$ uv run pytest tests/commands/test_roadmap_sweep_clone.py tests/commands/test_roadmap_sweep_snapshot.py -q`
- [x] 1.3 Keep all data when `service.repos` names no repository
  - Verification: `$ uv run pytest tests/roadmap/test_absent_repo_cleanup.py -q`
- [x] 1.4 Name the missing folder in the process seam
  - Verification: `$ uv run pytest tests/core/test_process.py tests/github/test_github_metrics.py -q`
- [x] 1.5 Read the clone in the metrics job with no fetch
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_throttle_wait.py tests/roadmap/test_roadmap_inbox_requests.py -q`

## 2. Documents

- [x] 2.1 Record the clone path in the status history of ADR 0022, and correct the complete sweep in `docs/TELEMETRY.md` and `docs/CLUSTER.md`
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Remove the requirement, the constant, the message and the document text of the retired lane clones
  - Verification: `$ ! git grep -nE 'RETIRED_CLONE_DIRNAMES|run_lane_state_unremoved|triage-clone' -- src docs`

## Workflow follow-up

- Pending an agent: 1 hour after the release, query `devops_cli_project_commits` with the job label `roadmap-metrics`. Each repository with release tags has series.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
