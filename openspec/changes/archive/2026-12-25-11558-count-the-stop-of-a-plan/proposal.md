# Proposal

## Why

When the reviews of a plan pull request use up their fix rounds, the watch row stops the item and writes a `stopped` result line for `implement` (#11558). No implement Job ran for that plan, so the implement grade falls and the `RoadmapJobGradeDrop` alert names the wrong job, and the stage grade stays high because the same plan counts as staged. The watch row must attribute the stop to `stage`, and the grade report must count the staged line and the stop as one stopped attempt of `stage`.

## What Changes

- The watch row stops an unowned plan draft through the existing stop flow: the stop comment, Status Blocked, `implement.stopped`, the class and `implement.result` stay unchanged. It writes one `stage` `stopped` result line with the class, `pull` set to the plan pull request, `row=watch` and the item effort, and writes no `implement` result line.
- A delivery draft keeps the existing `implement` `stopped` result line with the class, `pull`, `row=watch`, `step=pull_request` and `error=none`, also when the delivery is on the branch of its plan and `implement.pr` names its pull request.
- `StageResult` gains `STOPPED = "stopped"`. The stage contract in `JOB_RESULTS` and the generated table of `docs/roadmap/job-success.md` list `stopped` and the `pull` field of a watch-row stop.
- `devops roadmap eval grades` reads `stage` `staged` lines by `plan` and `stage` watch-row `stopped` lines by `pull`. For each such stop it takes one `staged` line of the same repository, item and `plan` out of the window attempts, successes and first passes, so one staged line and its stop count as one stopped attempt of `stage`. The version rows, trend windows, dashboard and plan outcome count the lines as written.
- The hand-written roadmap documents `docs/roadmap/job-success.md` and the `RoadmapJobGradeDrop` row of `docs/CLUSTER.md` state that rule, and the delta on `roadmap-implement-job/stops` updates `openspec/specs/roadmap-implement-job/stops/spec.md` when the change archives.
- The watch-row and grade-report behavior changes carry spec deltas on `roadmap-watch-row`, `roadmap-job-grades` and `roadmap-implement-job/stops`. The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-watch-row`: an added requirement states that a watch-row stop writes one `stopped` result line for the recorded role of the pull request: `stage` for a plan draft that is not `implement.pr`, and `implement` for a delivery draft, also on the plan branch; it writes no line of the other job.
- `roadmap-job-grades`: an added requirement states that each `stage` watch-row stop removes one `staged` line of the same repository, item and plan from the window attempts, successes and first passes, and the stop line counts as written.
- `roadmap-implement-job/stops`: an added requirement states that a plan-draft stop is a `stage` result and a delivery stop stays an `implement` result; the existing step and error naming requirement is scoped to the delivery stop of the watch row.

## Impact

- Source: `src/devops_cli/roadmap/watch_row.py`, `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/job_result.py`, `src/devops_cli/roadmap/job_grade_report.py`.
- Tests: `tests/roadmap/test_roadmap_watch_row.py`, `tests/roadmap/test_job_grade_report.py`, `tests/roadmap/test_job_result.py`, `tests/roadmap/test_plan_outcome.py`.
- Documents: `docs/roadmap/job-success.md`, `docs/CLUSTER.md`; `uv run devops docs generate` rewrites the generated `JOB_RESULTS` block from `job_result.py`.
- No new dependency, setting, manifest, metric or egress. The stop records, clear rules, review flow and stage Job are unchanged.

## Feasibility

**Premise verdict:** holds

- This checkout is on a branch from `origin/main` at `5e701b6f9` (devops-cli 0.426.1); on that tree `_stop_unowned_draft` (`src/devops_cli/roadmap/watch_row.py:789-855`) calls `log_job_result(RoadmapJob.IMPLEMENT, ...)` for every stop at lines 846-855, although `WatchState.is_plan` holds the plan kind (`src/devops_cli/roadmap/steps/watch.py:117`) and `steps/watch.py:463-467` routes `ReviewNext.STOP` and `ReviewNext.GIVE_UP` to `DueStep.STOP`.
- The GraphQL read picks the plan record first (`src/devops_cli/roadmap/watch_row.py:1414-1422`), so a delivery on its plan branch also has `is_plan` true. `_delivery_draft` decides the delivery from `ImplementRecordKey.PR` (`watch_row.py:736-748`), and `_drafted_delivery(store, staged=True)` in `tests/roadmap/test_roadmap_watch_row.py:635-652` models that case. The role check must therefore test `implement.pr` before `stage.pr`.
- `job_grade_report` currently replaces only `implement` `drafted` lines with watch-row stops: `GradeQueryKind.WATCH_STOPS` filters `roadmap_job="implement"` (`src/devops_cli/roadmap/job_grade_report.py:819-825`), and `_workflow` applies `_forge_counts` only for `RoadmapJob.IMPLEMENT` (`job_grade_report.py:1514-1519`). Stage lines write `plan=<pull>` only for `staged` (`src/devops_cli/roadmap/stage/stage.py:2344-2345`).
- `uv run pytest -q -n 4 tests/roadmap/test_roadmap_watch_row.py -k "stop_of_the_watch_row_logs or drafted_delivery_draft_that_no_unit_takes"` passed 8 tests in 31.77 s on this tree and shows the present stop flow, record marks and log line behavior.
- The issue's alternatives check records verdict `none` with `Tool: none found` on 2026-12-25. No open tool covers this internal selection of the job name of one result line.

## Existing Tool Considered

The alternatives check in the body of #11558 records `none`: no open library or tool selects the job name of a roadmap result line or replaces a staged line with a watch-row stop. The change edits the existing watch-row and grade-report code, uses the existing `log_job_result` and Loki query machinery, and adds no dependency. Cost to build: about 15,000 tokens and about half a day; cost to keep and fix: about 1,000 tokens each month. Internal code deleted: none.
