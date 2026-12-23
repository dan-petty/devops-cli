# Design

## Decisions
- **One function decides if a run goes on.** `keep_going` serves the rows, the status pages and the repositories, so the two errors that end a run have one definition. `tests/commands/test_roadmap_sweep_failures.py` shows each case.
- **The error of Valkey leaves its `RoadmapRunError`.** The command ends with the exit code of the error that it raises (`_failure_of` in `src/devops_cli/main.py`). `RoadmapRunError` gives 1, and `SharedStateUnavailableError` gives 75. The template `roadmap-sweep` tries again only for 75.
- **`run_due_jobs` does not change.** The Service and `devops roadmap run` also call it, and each one has its own rule for a failed round.
- **A run with a failed part raises one `RoadmapRunError` at its end.** The log, the exit status and the `error.type` of the command then have the same form as for `devops roadmap run`.
- **The metrics job reads the clone of the sweep.** A second set of clones would add its files to the same volume.
- **The metrics job runs no fetch in that clone.** The two jobs can start in the same minute, and the metrics job takes no sweep lock. Two fetches at one time fail with `cannot lock ref`. `waits_behind_throttle` is the one part of the job that fetched. It now reads the branches of the last fetch (`tracked_heads`, and `fetch=False` for the plans and the branch authors). The counts can be as old as the last sweep.
- **`devops roadmap inbox --kind stalled` uses the same check.** `model_clone` fetches each branch just before it, so the command loses no data.
- **The two errors that end a run also end the loop over the items of a row.** `STOP_THE_RUN` in `stage.py` is the one list, and `write_each` and the row `open` use it. A search for the error in the text of `RoadmapStageError` in `keep_going` would hide the cause.
- **The clone folder has lower case names, as section 7 of ADR 0022 says.** The cleanup knows only the lower case name of a Valkey key. A test with the repository `Example/Roadmap` shows that the sweep, the metrics job and the cleanup use one folder.
- **An empty repository list starts no cleanup.** Before this change the cleanup named a folder that never existed. Now it deletes a real clone, so a setting that names no repository must not make each repository absent.

## Limits
- A repository whose configured name has capital letters gets a new clone in the lower case folder. The clone in the old folder stays on the volume.
- `cleanup_absent_repositories` has no caller under `src/`. This change corrects its path and its guard, and does not start it.

- The capability `roadmap-service-lanes` still describes other parts of the lane workers that #10978 deleted. This change removes only the requirement that names the clone of the sweep.

## Rejected alternatives
- **Catch the error only in the loop of `sweep_cmd`.** Rejected: `run_sweep_for_repo` runs the rows of a repository, so the rows after the failed one would still get no work.
- **Catch only `DevOpsCLIError`.** Rejected: a read of `run_due_jobs` before its rows can raise another error, such as `subprocess.TimeoutExpired`. That error would end the run for each later repository.
- **Move the clones to `roadmap/repos/<owner>/<name>/clone`.** Rejected: each repository would get a second clone on the volume, and the old one would stay.
- **Make or update a clone in the metrics job.** Rejected: two jobs would write one clone at the same time, or the volume would hold two clones.
- **Put the sweep and the metrics job behind one lock for each clone.** Rejected: a sweep can hold the lock for minutes, so the metrics job would wait or send no data. A job that only reads needs no lock.
- **Correct the message only in `_git_output`.** Rejected: `run` in `src/devops_cli/core/process.py` writes the message, and each caller with a missing folder gets it.
