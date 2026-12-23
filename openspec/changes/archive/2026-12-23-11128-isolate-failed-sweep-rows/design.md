# Design

## Decisions
- **One function decides if a run goes on.** `keep_going` serves the rows, the status pages and the repositories, so the two errors that end a run have one definition. `tests/commands/test_roadmap_sweep_failures.py` shows each case.
- **The error of Valkey leaves its `RoadmapRunError`.** The command ends with the exit code of the error that it raises (`_failure_of` in `src/devops_cli/main.py`). `RoadmapRunError` gives 1, and `SharedStateUnavailableError` gives 75. The template `roadmap-sweep` tries again only for 75.
- **`run_due_jobs` does not change.** The Service and `devops roadmap run` also call it, and each one has its own rule for a failed round.
- **A run with a failed part raises one `RoadmapRunError` at its end.** The log, the exit status and the `error.type` of the command then have the same form as for `devops roadmap run`.
- **The two errors that end a run also end the loop over the items of a row.** `STOP_THE_RUN` in `stage.py` is the one list, and `write_each` and the row `open` use it. A search for the error in the text of `RoadmapStageError` in `keep_going` would hide the cause.

## Rejected alternatives
- **Catch the error only in the loop of `sweep_cmd`.** Rejected: `run_sweep_for_repo` runs the rows of a repository, so the rows after the failed one would still get no work.
- **Catch only `DevOpsCLIError`.** Rejected: a read of `run_due_jobs` before its rows can raise another error, such as `subprocess.TimeoutExpired`. That error would end the run for each later repository.
