# Design

## Decisions
- Option C of the issue: the reason text goes to the Job log, and the name fields go to the result line. `job_result.py` allows no free text on the result line.
- `StopFacts.step` is an `ImplementStep` key. Pydantic refuses an unknown step when `publish` reads `outcome.json`, so the agent phase cannot put text in the step. The display name stays in the comments and in `implement.stopped`, because `devops roadmap explain`, `devops roadmap inbox` and the left-out reason show it.
- The record keeps the key in a new key `implement.stop_step`, not in `implement.stopped`. `implement.stopped` is read in 12 places, and the Service writes `job` there for a stop of its own (`CONST_ROADMAP_IMPLEMENT_JOB_STEP`), which the runner did not record.
- The Job line keeps `Failure class` at its start and adds `Reason:`, so the queries of the issue apply as they are. The reason is masked first, then cut to its first line, then shown with `shown`, which escapes control characters and cuts at 300 characters with `...`.
- The result line holds `step` and `error` only on a `stopped` line, the line that the live check reads.

## Rejected alternatives
- A: the Job log only. Rejected: it gives no field that a Loki `sum by` can group (issue #9275, Possible fixes).
- B: the result line only. Rejected: `job_result.py:16-19` forbids text of a log on the line, so the reason stays only on GitHub.
- Keep the display text in `StopFacts.step` and map it back to a key for the result line. Rejected: the map depends on the words of `implement_step_names` (`messages.py`), and `log_job_result` writes `pull request` as `other`.
