# Proposal: #11128 and #11129

## Why
One failed row ends the whole sweep, so the rows and repositories after it get no work in that run (#11128). One status page that does not answer ends the metrics job in the same way. The metrics job also reads a clone folder that no code makes, so the release metrics have no data and the job still ends with success (#11129).

## What Changes
- `keep_going` in `src/devops_cli/roadmap/sweep.py` logs the error of one part of a run and lets the run go on. A part is a row, a status page or a repository. The command then ends with status 1 and names each failed part.
- A refused identity still ends the run at once. `SharedStateUnavailableError` ends it at once with status 75, also when a `RoadmapRunError` holds that error.
- A sweep with a failed row sends no success time for its repository.
- `repo_clone_path` in `src/devops_cli/roadmap/run.py` gives the one clone folder to `ensure_checkout`, the metrics job and the cleanup of an absent repository. The change deletes `sweep_clone_path`.
- The metrics job runs no `git fetch` in that clone, because a sweep can fetch in it at the same time.
- The log names the part that ended the run, and its repository.
- `write_each` and the row `open` raise a refused identity and `SharedStateUnavailableError`, and do not record them as the failure of one item. The inbox read, the traffic read and the item age read of the metrics job raise them too.
- The metrics of a repository with no clone fail, and the error names the folder and the repository.
- `cleanup_absent_repositories` changes nothing when `service.repos` names no repository, because its path now names a real clone.
- The process seam names a missing working directory, and not the program, when a child cannot start in it.

The change fits one pull request. Both issues change the same files.

## Capabilities
- New: `roadmap-sweep`.
- Modified: `metric-instruments`, `process-seam`, `roadmap-service-deployment`, `roadmap-service-lanes`.

## Impact
A sweep or metrics run with a failed part takes more time than before, because it does the rest of its work. The output line of each repository in `devops roadmap sweep` also shows the number of failed parts. The path of a clone has the owner and the name in lower case. No manifest, time limit or setting changes.

## Feasibility
- `run_due_jobs` puts the error of a row in the `ExceptionGroup` that is the cause of its `RoadmapRunError` (`_raise_for_rows` in `src/devops_cli/roadmap/run.py`). Before this change, no code between it and `sweep_cmd` caught that error.
- `sweep_clone_path` gave `roadmap/repos/<owner>/<name>/clone`. `ensure_checkout` writes `roadmap/<owner>/<name>/clone`. `git grep -n sweep_clone_path` showed no code that makes the first folder.
- Both WorkflowTemplates mount the claim `roadmap-service-home` at the folder of `DEVOPS_CLI_DATA_DIR`, so the metrics pod sees the clone of the sweep.
- `subprocess` raises `FileNotFoundError` for a missing program and for a missing `cwd`. The seam gave the first message for both.

## Existing Tool Considered
The Python standard library covers the need: `contextlib.contextmanager` and `try` with `except`. The change uses `identity_refused` and `ensure_checkout`, which exist, and adds no dependency. It deletes `sweep_clone_path` and the constant `CONST_ROADMAP_RUN_RETIRED_CLONE_DIRNAMES`, which no code used.
