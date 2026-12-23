# Proposal: #11128

## Why
One failed row ends the whole sweep, so the rows and repositories after it get no work in that run (#11128). One status page that does not answer ends the metrics job in the same way.

## What Changes
- `keep_going` in `src/devops_cli/roadmap/sweep.py` logs the error of one part of a run and lets the run go on. A part is a row, a status page or a repository. The command then ends with status 1 and names each failed part.
- A refused identity still ends the run at once. `SharedStateUnavailableError` ends it at once with status 75, also when a `RoadmapRunError` holds that error.
- A sweep with a failed row sends no success time for its repository.
- The log names the part that ended the run, and its repository.
- `write_each` and the row `open` raise a refused identity and `SharedStateUnavailableError`, and do not record them as the failure of one item. The inbox read, the traffic read and the item age read of the metrics job raise them too.

The change fits one pull request. #11129 changes the same files, so the two issues share it.

## Capabilities
- New: `roadmap-sweep`.
- Modified: `metric-instruments`.

## Impact
A sweep or metrics run with a failed part takes more time than before, because it does the rest of its work. The output line of each repository in `devops roadmap sweep` also shows the number of failed parts. No manifest, time limit or setting changes.

## Feasibility
- `run_due_jobs` puts the error of a row in the `ExceptionGroup` that is the cause of its `RoadmapRunError` (`_raise_for_rows` in `src/devops_cli/roadmap/run.py`). Before this change, no code between it and `sweep_cmd` caught that error.

## Existing Tool Considered
The Python standard library covers the need: `contextlib.contextmanager` and `try` with `except`. The change uses `identity_refused`, which exists, and adds no dependency.
