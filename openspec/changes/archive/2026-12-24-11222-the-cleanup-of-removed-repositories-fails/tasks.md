# Tasks

## 1. Behavior: the cleanup skips a key that is no repository and deletes the clone

- [x] 1.1 Write the test in `tests/commands/test_roadmap_sweep_clone.py` that runs `devops roadmap sweep` with the real `cleanup_absent_repositories` on a data folder with the shared request window key `roadmap:v1:limits:LIMITER/abc/all/4000/1/hour`, a waiting record of 8 days for a repository that `service.repos` does not name, (`Zeta/Gone`, which sorts after `limiter/`), and the clone folder `repo_clone_path(isolate_data_dir, ...)` of that repository. Assert that the status is 0, the clone folder is gone, the log holds no `Absent repository cleanup failed after sweep` and the window key stays, and see it fail
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_sweep_clone.py -q`
- [x] 1.2 Return the `key` of `repo_ref_or_none(parts[3])` from `_extract_repo_key` in `src/devops_cli/roadmap/sweep.py`, or `None` when the helper gives `None`, delete the `/` test it replaces, and give `_run_absent_repo_cleanup` the value `service_state_dir().parent` in `sweep_cmd` (`src/devops_cli/commands/roadmap_jobs.py`)
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_sweep_clone.py tests/roadmap/test_absent_repo_cleanup.py tests/commands/test_roadmap_sweep_snapshot.py -q`

## Workflow follow-up

- Pending an agent: 24 hours after the first full sweep on the deployed release, post the count in one comment on the item. The first code span of the bullet holds the query `sum(count_over_time({service_name="roadmap-sweep"} |= "Absent repository cleanup failed after sweep" [24h]))`. The count was 133 in the 24 hours before 2026-12-24 08:15 UTC and must be 0. Add a control count to the same comment: the lines of `roadmap-sweep` with the `service_version` of the deployed release in the same window. It must be above 0, because a count of 0 errors alone does not show that a sweep ran. Do not use the gauge `roadmap_absent_repositories`: it does not get to Prometheus before #11126 is live.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
