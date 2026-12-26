# Design

## Context

See `proposal.md` for the problem. The facts that shape the design, each verified in this checkout (`5e701b6f9`, devops-cli 0.426.1):

- `_stop_unowned_draft` (`src/devops_cli/roadmap/watch_row.py:789-855`) runs the stop flow for a pull request whose due step is `stop`. `steps/watch.py:463-467` maps `ReviewNext.STOP` and `ReviewNext.GIVE_UP` to `DueStep.STOP`, and `_evaluate_pull` calls `_stop_unowned_draft` at `watch_row.py:672` and puts `is_plan` in `WatchState` at `watch_row.py:617` (`WatchState.is_plan` is at `steps/watch.py:117`). The function logs one `RoadmapJob.IMPLEMENT` `stopped` line at `watch_row.py:846-855` for every stop.
- The GraphQL read takes a pull request as the plan when `recorded_plan(item)` matches its number and head branch (`watch_row.py:1414-1422`, `_is_plan_of` at `:439-443`), before it takes it as a delivery. A delivery that uses the plan branch therefore has `is_plan` true and `state.delivery` true; `_delivery_draft` identifies it through `ImplementRecordKey.PR` (`watch_row.py:736-748`). The test helper `_drafted_delivery(store, staged=True)` (`tests/roadmap/test_roadmap_watch_row.py:635-652`) covers that case.
- The grade report handles watch-row stops only for implement: `GradeQueryKind.WATCH_STOPS` filters `roadmap_job="implement"` (`src/devops_cli/roadmap/job_grade_report.py:819-825`), `_watch_stops` reads `pull` (`job_grade_report.py:1259-1268`), and `_workflow` applies `_link` and `_forge_counts` only when `job == RoadmapJob.IMPLEMENT and verdicts is not None` (`job_grade_report.py:1514-1519`). Stage writes `plan=<pull>` only on `staged` lines (`src/devops_cli/roadmap/stage/stage.py:2344-2345`).
- `docs/roadmap/job-success.md` lines 9-47 are generated from `JOB_RESULTS` (`src/devops_cli/roadmap/job_result.py:751-775`, renderer at `job_result.py:922-969`) and the `stage` row currently names only `staged`, `needs_split`, `failed` and `degenerate`. The hand-written forge-outcome rule is at `docs/roadmap/job-success.md:133-143`, the alert row at `docs/CLUSTER.md:167`, and the watch-row delivery-stop step/error requirement at `openspec/specs/roadmap-implement-job/stops/spec.md:350-363`.

## Goals / Non-Goals

**Goals:**

- A watch-row stop of a plan draft writes one `stage` `stopped` result line and no `implement` result line.
- A watch-row stop of a delivery draft keeps its `implement` `stopped` line, including a delivery on the plan branch named by `implement.pr`.
- `devops roadmap eval grades` counts one `staged` line and the watch-row stop of the same plan as one stopped `stage` attempt, including with no bot configured.
- The hand-written roadmap documents, the generated job-result table and the stops spec state the rule.

**Non-Goals:**

- No change to the stop comment, Status Blocked, `implement.stopped`, `implement.result` or the clear rules. The plan report of the issue is about the job of the result line only; the `merged` clear rule reads the existing record fields.
- No change to the Prometheus recording rules, the dashboard queries, version rows, trend windows or the plan outcome funnel. They count result lines as written, as they already do for the implement `drafted`/`stopped` pair (`docs/roadmap/job-success.md:143`).
- No change to the stage Job, the review Job, the fix-checks Job or their result lines.
- No change to `stage_plan_query` or the plan outcome parser (`src/devops_cli/roadmap/plan_outcome.py:132-139`, `:359-372`).

## Decisions

### D1: Select the stop job from the recorded role of the pull request

In `_stop_unowned_draft`, choose the line job before `log_job_result`:

- If `item.job_record.get(ImplementRecordKey.PR) == str(state.pull)`, the pull request is the delivery. Keep `RoadmapJob.IMPLEMENT`, `ImplementResult.STOPPED.value`, `counts={"pull": state.pull}` and `names={**WATCH_STOP, **stop_names(ImplementStep.PULL_REQUEST, None)}`.
- Else if `state.is_plan`, the pull request is the plan. Write `RoadmapJob.STAGE`, `StageResult.STOPPED.value`, the same `failure=klass`, `counts={"pull": state.pull}`, `names=WATCH_STOP` and `effort=item_effort(held)`.
- Else keep the existing `implement` line so that other stop cases of a bot pull request do not change.

The order matters: `_process_graphql_nodes` sets `is_plan=True` from `_find_plan_item` before it considers a delivery (`watch_row.py:1414-1422`), so a delivery on the plan branch has both `is_plan` and `delivery` true. Checking `implement.pr` first keeps that delivery on `implement`; checking `state.is_plan` alone would send it to `stage` and break the acceptance criterion. The test `test_a_drafted_delivery_draft_that_no_unit_takes_stops_its_item_once` with `staged=True` (`tests/roadmap/test_roadmap_watch_row.py:717-752`) shows the record shape that the check must handle.

Rejected:

- **Select by branch name.** A delivery on the plan branch uses the same branch as its plan; `recorded_plan` compares the branch for the plan record (`recorded_plan` in `src/devops_cli/roadmap/stores/store.py:1531-1548`), so the branch cannot distinguish the two roles.
- **Select by pull request title.** Titles change before a stop, as the issue evidence shows for #11314, #11451, #11454 and #11471; `plan_issue` is also used only for the pre-merge hold (`watch_row.py:1364-1365`) and not as the item record.
- **Select by `state.is_plan` alone.** A delivery on the plan branch has `is_plan=True` because the plan record matches first (`watch_row.py:1414-1422`), and the existing delivery test with `staged=True` (`tests/roadmap/test_roadmap_watch_row.py:717-752`) would get a stage line instead of its implement line.
- **Stop writing the stop result line for plans.** The result of the plan would remain visible only as `staged`, which is the grade too high that the issue reports; `stage` must show the stop.

### D2: Name the pull request in `pull` on the stage stopped line

The stage stop line uses `counts={"pull": state.pull}` and `names=WATCH_STOP`, the same fields as the implement watch-row stop line. The stage `staged` line uses `plan` (`stage.py:2344-2345`). Using `plan` on the stopped line would make `stage_plan_query` (`plan_outcome.py:132-139`) count a stopped plan as a staged plan, because that query filters only `roadmap_job="stage"` and `plan=`, with no result filter. Using `pull` keeps that query unchanged and lets the grade report join a `staged` line's `plan` to a stopped line's `pull`.

`StageResult` gains `STOPPED = "stopped"` in `src/devops_cli/roadmap/stage/stage.py:2192-2198` so the result name is typed, and `JOB_RESULTS` for `RoadmapJob.STAGE` (`src/devops_cli/roadmap/job_result.py:751-768`) lists `stopped` with the `pull` field. `SUCCESS_RESULTS[RoadmapJob.STAGE]` stays `{"staged"}` (`job_result.py:215`), so the stop is a failure and `first_pass` is false. `stop_names` stays out of the stage line because it names the implement step and error; the stage line carries `row=watch` only.

Rejected:

- **Use `plan` on the stage stopped line.** `stage_plan_query` counts any stage line with `plan=`; adding stopped lines changes the plan grouping without a result filter (`plan_outcome.py:132-139`).
- **Keep the implement line and add a stage line.** That counts one plan stop as a failure of both jobs and keeps the wrong job grade that the issue reports.
- **Add implement step and error names to the stage line.** `stop_names` is the implement stop contract (`job_result.py:612-616`), and the stage stop is not an implement step; the stage line keeps the existing `stage` result-line shape.

### D3: Replace one staged line per stage watch stop in the grade report

Add two count query kinds to `src/devops_cli/roadmap/job_grade_report.py`:

- `GradeQueryKind.STAGED = "staged"` filters `roadmap_job="stage" | result="staged" | infra="false"`, extracts `first_pass` and `plan`, and keeps `repo, item, plan, first_pass`.
- `GradeQueryKind.STAGE_WATCH_STOPS = "stage_watch_stops"` filters `roadmap_job="stage" | result="stopped" |= " row=watch "`, extracts `pull`, and keeps `repo, item, pull`.

Both use `_lines(repo, _ITEM_FIELDS)` so the `--repo` filter and the item field parse as the existing `DRAFTED` and `WATCH_STOPS` queries do (`job_grade_report.py:809-825`). Add both to `_COUNT_KINDS` so the series-limit splitter applies (`job_grade_report.py:333-344`, `:2112`).

Parse the answers into a list of `_Staged` entries (repo, item, plan, lines, first_pass) and a `Counter` keyed by `(repo.casefold(), item, pull)` like `_watch_stops` (`job_grade_report.py:1259-1268`). Add `_link_stage(staged, stops, repo)` that groups staged lines by `(item, plan)` for the repository and returns the number of removed lines and removed first-pass lines:

- `taken = min(stops_for_plan, staged_lines_for_plan)`;
- `removed_first_pass = min(taken, first_pass_staged_lines_for_plan)`.

In `_workflow`, for `job == RoadmapJob.STAGE` (with no `verdicts` requirement), subtract `removed` from `counts.attempts`, `counts.successes` and `counts.all_successes`, and subtract `removed_first_pass` from `first_pass`. The stopped line itself already counts in `COUNTS`, `CLASSES` and, when non-infrastructure, in the ratio; removing the staged success leaves one stopped attempt, and an infrastructure-class stop remains in `infra` with no staged success. Keep the cap so a stop with no staged line in the window counts as written.

Rejected:

- **Count both the staged line and the stage stop.** The row counts two attempts for one plan, which the issue explicitly names as the fault to avoid.
- **Drop the stage stop line from the grade.** The stopped plan disappears from `stage` and the grade stays too high (the issue's evidence and expected behavior).
- **Apply the replacement only when `service.github_app.slug` is set.** The stage stop link reads only result lines, not GitHub pull requests; gating on verdicts would make the grade wrong with no bot and would not express the requirement.
- **Change the Prometheus recording rules.** The issue acceptance names the grade report test and the documentation row, not the recording-rule pipeline; the rule statement in the docs makes the job attribution explicit. A separate issue can change the recording rules if the raw-line ratio needs it.

## Risks / Trade-offs

- **The stop record still says implement.** `implement.stopped`, `implement.result`, the stop comment and the clear rules stay as they are so `implement: retry` and the `merged` clear rule keep working (`openspec/specs/roadmap-implement-job/stops/spec.md:384-394`, `watch_row.py:835-842`). A reader of the record sees the existing stop fields; the result line and the grade report now name `stage`.
- **A stage stop outside the query window.** If the staged line is older than the window or missing, `taken` is 0 and the stop line counts as written, as the spec scenario describes. The grade report does not invent a staged success to remove.
- **First pass with several staged lines for one plan.** When a plan has both first-pass and other staged lines, the replacement removes up to the number of stops from the first-pass lines first (`min(taken, first_pass_staged_lines_for_plan)`). The common case is one staged line and one stop, where both are removed.
- **Raw-line views differ.** Versions, trend windows, the dashboard and the plan outcome funnel keep counting result lines as written, consistent with the existing implement forge-outcome rule (`docs/roadmap/job-success.md:143`). The hand-written section states that boundary.
- **The stage query pair adds two Loki queries.** Each report sends two more metric instant queries per window; they use the same `_lines` and `count_over_time` shape as the existing `DRAFTED`/`WATCH_STOPS` pair and the fake Loki evaluator already supports their pipeline forms (`tests/support/fakes/loki.py`).
