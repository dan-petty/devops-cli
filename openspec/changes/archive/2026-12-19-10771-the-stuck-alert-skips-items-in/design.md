# Design

## Context

See `proposal.md` - Why. The stalled-item check has two entry points: `stalled_items` (`src/devops_cli/github/metrics.py:835-868`) for `devops roadmap inbox --kind stalled` and `get_item_age_metrics` (`src/devops_cli/github/metrics.py:871-958`) for the metrics row. Both skip a parked item through `_is_parked` (`src/devops_cli/github/metrics.py:771-779`) and call `is_stalled` (`src/devops_cli/roadmap/phase.py:283-329`). Neither reads the stage or implement selection, so an item that passes a filter but waits behind a limit is counted as stalled.

`devops roadmap explain` already computes the job verdicts with the real selection functions: `read_stage_selection` (`src/devops_cli/roadmap/stage/stage.py:1316`) and `plan_implement` (`src/devops_cli/roadmap/implement/implement.py:659`). The run limit appears as `beyond` from `walk_named` (`src/devops_cli/roadmap/stage/stage.py:328-359`), which `_verdict` reports with `item_left_limit` (`src/devops_cli/roadmap/explain.py:96-106`). The stage Planned limit appears as a `LeftOut` with kind `QUEUE_FULL` (`src/devops_cli/roadmap/stage/stage.py:466`, `:619-628`). The implement selection has the same `beyond` field (`src/devops_cli/roadmap/implement/implement.py:200-210`, `:625-656`). `due_jobs` names the due stage or implement job for an item (`src/devops_cli/roadmap/due.py:213`) and skips claimed, person-cause and running items (`src/devops_cli/roadmap/due.py:98-110`).

The metrics row has the repository clone at `clone = _job_clone("metrics", clone_path)` (`src/devops_cli/roadmap/run.py:1151`) and calls `collect_project_metrics_report(root=clone, ..., item_ages=True)` (`src/devops_cli/roadmap/run.py:1153-1160`). The inbox command calls `stalled_items` with no clone (`src/devops_cli/commands/roadmap_items.py:177`) and `inbox_requests` lists no clone read for `--kind stalled` (`src/devops_cli/roadmap/request_plan.py:1387-1418`).

## Goals / Non-Goals

**Goals:**

- Use the same stage and implement selection as `devops roadmap explain` for the stalled-item check.
- Omit an item that is left out only by the stage run limit, `roadmap.stage.planned_limit` or the implement run limit.
- Keep a rule failure and a failed unit stalled.
- Use one decision path for the stalled list and the stalled metric.
- Give the metric row and the inbox command a clone for the selection.

**Non-Goals:**

- Change the stage limit, `roadmap.stage.planned_limit`, the number of stage or implement Jobs, or any other throttle setting. The current defaults are 3 (`src/devops_cli/config/defaults.py:1053`), 20 (`:1069`) and 1 (`:1089`).
- Change the rule order or the output of `devops roadmap explain`.
- Change the person-cause, claim, tracker, task or running-unit exclusions of `is_stalled`.
- Add a new setting, dependency, manifest resource or credential.

## Decisions

### D1: Add a multi-probe walk to the existing selection functions

`walk_named` (`src/devops_cli/roadmap/stage/stage.py:328-359`) judges an item after the limit only when its number equals `probe`. Add an optional `probes: Collection[int] = ()` parameter that judges every item in the set after the limit and puts it in `left_out` when a rule fails or in `beyond` when it passes every rule. Pass `probes` through `select_stageable` (`stage.py:700`), `read_stage_selection` (`stage.py:1316`), `_walk_passes` (`src/devops_cli/roadmap/implement/implement.py:625`) and `plan_implement` (`implement.py:659`). Keep `probe` for `devops roadmap explain` so its behavior does not change.

The stalled check needs the verdict of every old item, including items after the limit. One walk with all candidates as probes reads the heads, plans, changes and checks once. It also avoids a second copy of the rules that could disagree with the selection.

### D2: Add one throttle-wait classifier in `explain.py`

Add a function `waits_behind_throttle` in `src/devops_cli/roadmap/explain.py`. It takes the store, repository, clone, items, stage and implement filters, the stage, planned and implement limits, pulls, running units and the clock. It reads `_Reads` once (`explain.py:232-240`), calls `due_jobs(DueSubject(...))` for each item, and runs `read_stage_selection` once with the stage-due candidate numbers as `probes` and `plan_implement` once with the implement-due candidate numbers as `probes`.

For each item, the classifier considers only a due job whose filter selects the item. A due job is a throttle wait when the item is in `beyond`, or, for stage, when its `LeftOut.kind` is `LeftOutKind.QUEUE_FULL`. A due job that takes the item or leaves it out with another rule is not a throttle wait. The item waits behind the throttle when it has at least one due stage or implement job and every such job is a throttle wait. This keeps a rule failure stalled: a failed stage unit writes `stage.failed_at` and `_failed_lately` (`stage.py:630-650`) leaves the item out with `FAILED_LATELY`, not `QUEUE_FULL` or `beyond`. Items with no due stage or implement job stay outside the set.

### D3: Add the throttle result to the pure stalled predicate

Add `waits_for_throttle: bool = False` to `is_stalled` (`src/devops_cli/roadmap/phase.py:283`). When it is true, `is_stalled` returns false. Existing callers keep the old behavior, and the rule remains a pure predicate that tests can call offline.

### D4: Use one parked and stalled decision in the metric and list

Add `source: Path | None = None` to `stalled_items` and `get_item_age_metrics`. When `source` is given, call `waits_behind_throttle` once for the open items and pass `item.number in throttled` to `is_stalled`. Extract one helper for the parked/stalled decision and call it from both loops, so the list and the metric cannot disagree. When `source` is None, the throttle set is empty: the existing direct callers and tests that have no clone keep their present behavior, and the production callers always pass the clone.

Pass `source=clone` from `_run_metrics_adapter` through `collect_project_metrics_report` (`src/devops_cli/github/metrics.py:1240`) and `_read_item_ages` (`metrics.py:986`) to `get_item_age_metrics`. Add an explicit `source` parameter to `collect_project_metrics_report` instead of reusing `root`, because tests pass a non-clone `root` to collect release tags and the metrics row already has the clone. In `inbox_cmd` (`src/devops_cli/commands/roadmap_items.py:136`), pass `source=model_clone(target)` to `stalled_items` only for `--kind stalled`; `explain_cmd` already uses `model_clone` for the same selection. Extend `inbox_requests(..., stalled=True)` (`src/devops_cli/roadmap/request_plan.py:1387`) to list the clone and selection reads.

### D5: Update the observable texts and documents

Change the `devops_cli_roadmap_stalled_items` description in `ROADMAP_STALLED_ITEMS` (`src/devops_cli/telemetry/instruments.py:685`) to say that an item that waits behind the stage or implement limit is not stalled. Regenerate `docs/TELEMETRY.md` with `uv run devops docs generate`. Change the `RoadmapServiceItemStuck` description in `k8s/devops/monitoring/prometheus-rules-values.yaml:529-536` and its promtool fixture (`tests/fixtures/prometheus_rules/roadmap_service_items_tests.yaml`) to say that a throttle wait does not count. Update `docs/CLUSTER.md:195` and `docs/roadmap/inbox.md:45` to match.

## Rejected alternatives

- **Copy the limit test into the stalled check.** A second predicate over the stage and implement rules would repeat the rule order of `_Judge.reason` (`src/devops_cli/roadmap/stage/stage.py:444-466`) and `_Judge.judge` (`src/devops_cli/roadmap/implement/implement.py:348-385`). A later rule change could make the alert and `devops roadmap explain` disagree, which the issue names as the wanted result to avoid.
- **Call `explain_item` for each old item.** Each call reads the remote heads and plans (`src/devops_cli/roadmap/explain.py:232-240`), and `plan_implement` validates each change with `openspec` (`src/devops_cli/roadmap/implement/implement.py:556`) and reads pull status and checks for a staged item (`implement.py:530-552`). With the issue's about 50 items this repeats the same reads and subprocesses once for each item. One selection walk with all candidates as probes reads them once.
- **Put the throttle check in the alert rule.** The alert reads only `devops_cli_roadmap_stalled_items` (`k8s/devops/monitoring/prometheus-rules-values.yaml:530`) and has no per-item labels, so it cannot tell a throttle wait from a rule failure. The check belongs where the item facts and the clone are read.
- **Read the clone inside `get_item_age_metrics` from `root`.** `collect_project_metrics_report` uses `root` for the git tags and tests pass a temporary folder that is no clone (`src/devops_cli/github/metrics.py:1272-1284`). An explicit `source` parameter makes the metrics row pass its clone (`src/devops_cli/roadmap/run.py:1151-1160`) and keeps tests without a clone valid.

## Risks / Trade-offs

- The stalled check now reads git and, for a Staged item, pull status and checks through `plan_implement`. The metrics row already has a clone and a GitHub session; the inbox command fetches its model clone only for `--kind stalled`. A clone or selection read failure fails the inbox command and logs the metrics row warning as `_read_item_ages` does today (`src/devops_cli/github/metrics.py:986-1004`).
- A direct caller of `get_item_age_metrics` or `stalled_items` without `source` still counts a throttle wait. The production metrics row and the inbox command always pass `source`; the tests of the throttle behavior pass a clone.
- The stage `planned_limit` reason is `LeftOutKind.QUEUE_FULL`; a future limit kind must be added to the classifier in `waits_behind_throttle`. A test of the planned limit covers this mapping.
- The check uses the default branch and selection state of the clone at the time of the round, as `explain` does. It can differ from the Service round by the time of the next fetch; this is the same bound as the existing alert and `explain`.
