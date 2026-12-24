# Tasks

## 1. Behavior: the cleanup skips a key that is no repository and deletes the clone

- [ ] 1.1 Write the test in `tests/commands/test_roadmap_sweep_clone.py` that runs `devops roadmap sweep` with the real `cleanup_absent_repositories` on a data folder with the shared request window key `roadmap:v1:limits:LIMITER/abc/all/4000/1/hour`, a waiting record of 8 days for a repository that `service.repos` does not name, and the clone folder `repo_clone_path(isolate_data_dir, ...)` of that repository, and see it fail
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_sweep_clone.py -q`
- [ ] 1.2 Return `None` from `_extract_repo_key` in `src/devops_cli/roadmap/sweep.py` when `RepoRef` refuses the candidate, delete the `/` test it replaces, and give `_run_absent_repo_cleanup` the value `service_state_dir().parent` in `sweep_cmd` (`src/devops_cli/commands/roadmap_jobs.py`)
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_sweep_clone.py tests/roadmap/test_absent_repo_cleanup.py tests/commands/test_roadmap_sweep_snapshot.py -q`

## Workflow follow-up

- Pending an agent: run `uv run devops prometheus query roadmap_absent_repositories` after the first full sweep on the deployed release, and post in one comment on the item whether the gauge has a series and which value it holds.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
