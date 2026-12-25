# Design

## Decisions

- **The size of the plan gives the effort.** The Service counts the tasks of each plan that it stages (`plan_size` in `src/devops_cli/roadmap/stage/stage_size.py`) and records the counts as `stage.size`. The count is a fact of the design of the item. It is not a constant, and it does not come from the priority.
- **The limits are 5 and 20 tasks.** At most 5 tasks give `Low`, 6 to 20 give `Medium`, and more than 20 give `High` (`effort_of`). The numbers come from the plans that the Service staged in the 7 days to 2026-12-24:
  - 40 of these plans have an effort label. The median is 5 tasks for low and 8 for medium.
  - The rule gives the present label for 29 of the 40. A rule on the number of task groups gives it for at most 27.
  - An implement Job does not finish a plan with more than 20 tasks. The three such plans of these 7 days are #11126, #11298 and #11313. The Job of #11126 stopped with 29 open tasks. The records of the older plans #8979 (28 tasks) and #9557 (24 tasks) hold a stop too, and no record of such a plan holds a finished Job.
  - 19 of the 64 staged plans had no effort. They have 2 to 11 tasks, so each of them gets `Low` or `Medium`.
  - A second count, on the local listing of 2026-12-24 19:17 UTC, gives almost the same numbers. The rule agrees with 29 of 42 labels and the best rule on groups with 27 of 42. 20 of 62 plans had no effort.
- **One place writes it.** `run_implement_round` writes the effort after the Status sweep, the clear of the closed issues and the clear of the stops. So an item that the sweep makes Planned gets its effort in the same round. The write comes before the returns for a running Job, so a busy round does it too.
- **The items come from the listing of the round.** `missing_effort` reads the labels and the record of each item in `store.items()`, which the Status sweep read before. The pass sends no request for the choice.
- **The write follows `sync_statuses`.** The round reads the issue again just before the write, because the listing can be minutes old. A change of a person in between wins. One item that fails does not stop the others, and the row fails at its end. A rate limit stops the pass.
- **The size is the one that the stage job recorded.** A repair of the plan after that does not change the record. For example, the record of #11126 holds 22 tasks and its merged plan has 29. The effort of both is `High`.
- **A plan with no measure gives no effort.** An agent or a person can merge a plan that the Service did not stage. The round does not guess: the item keeps no effort, and `devops roadmap implement --plan --why` shows it.
- **A plan that a person rejected gives no effort.** The stage job then clears `stage.branch` and `stage.pr` and keeps `stage.size`. So the item needs a recorded plan pull request (`recorded_plan`), Ready or Planned. Without this rule, a plan that a person merges by hand after the rejection gets the effort of the rejected plan.
- **A removed label comes back.** When a person removes the effort of a planned bug item, the next round writes the effort of the plan. To keep an item out of the job, a person sets `effort/high` or claims the item.
- **The row `watch` reads the same rule.** The order of the rows is no problem: `SWEEP_ROWS` holds `implement` before `watch`, and no event moves `watch` forward, because that row has no `batch_keys`. The intervals are a problem. In a quiet repository, `implement` is due every 30 minutes (`k8s/devops/configmap.yaml`), and `watch` is due after 3 minutes (`DEFAULT_ROADMAP_WATCH_INTERVAL_MINUTES`), so it runs in each sweep. So the checks of a plan can pass before the round that writes the effort, and `watch` then marks the plan ready for the merge of a person. `test_watch_takes_the_effort_of_a_plan_that_no_round_labeled_yet_from_its_size` shows this on the base. `_item_effort_passes` now uses `missing_effort` for an item with no effort. The row writes no effort.
- **The commands stay read-only.** `plan_implement` does not write the effort, so `--plan`, `--why`, `--item` and `devops roadmap explain` write nothing.

## Rejected alternatives

- **Ask a model for the effort.** Rejected: the implement round runs in the pod of WorkflowTemplate `roadmap-sweep`. That pod holds no model key and ends after 600 seconds (`activeDeadlineSeconds` in `k8s/devops/workflowtemplate-roadmap-sweep.yaml`).
- **Give each alert item one effort, or an effort from its priority.** Rejected: #11289 asks for an effort from the design. The plans with no effort have 2 to 11 tasks.
- **Use the number of task groups.** Rejected: the best limits give the present label for 27 of 40 plans, and the number of tasks gives it for 29.
- **Write the effort when the stage job opens the plan.** Rejected: it leaves the items that are planned already, so the round needs the same write again.
- **Write the effort in the row `watch` too.** Rejected: two rows then write one label. The row needs only the value.
- **Take an item with no effort in the last effort pass.** Rejected: a plan with more than 20 tasks then gets a Job that does not finish it, and the item still shows no effort.
