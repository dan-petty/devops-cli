# Design

## Context

See `proposal.md` for the problem and the evidence. The state that shapes the approach:

- `plan_implement` (`src/devops_cli/roadmap/implement/implement.py:663`) selects the items. `run_implement_round` calls it with the plans that the round read once (`src/devops_cli/roadmap/implement/implement_submit.py:1030` and `:1053`), after the Status sweep (`:1033`). The CLI plan (`src/devops_cli/commands/roadmap_jobs.py:1237`), the runner prepare path (`:1301`) and `devops roadmap explain` (`src/devops_cli/roadmap/explain.py:191` and `:282`) call the same function read-only.
- The filter matches labels directly: `named_items` (`src/devops_cli/roadmap/stage/stage.py:373`) filters `_open_items` (`stage.py:366`), and `effort_passes` adds `effort/<value>` to each pass (`implement.py:159`). The default filter is `status=ready` and `status=planned` (`src/devops_cli/config/defaults.py:1092`), and the default effort set is `low` and `medium` (`defaults.py:1089`). A planned bug item with no `effort/*` label matches neither pass.
- The store writes a field family in one request with `set_field` (`src/devops_cli/roadmap/stores/store.py:1745`), and the GitHub store keeps the written issue in its listing cache (`src/devops_cli/roadmap/stores/github_store.py:2339`). A write before the walk therefore changes the label that the walk reads.
- The change folder of an issue is read at a revision with `tree_files` and `files_at` (`src/devops_cli/roadmap/plan_read.py:95` and `:101`), with the operation name `GIT_OPERATION` (`implement.py:134`).
- The structured call is `chat_structured` (`src/devops_cli/ai/client/structured.py:428`). `GatewayReviewJudge` shows the pattern of a task prompt loaded by `load_task_prompt` (`src/devops_cli/ai/task_loader.py:16`), `load_settings().ai.for_task(task)` and `get_llm_client(..., api_key=get_ai_api_key(settings))` (`src/devops_cli/roadmap/steps/review_judge.py:91` and `:105`). Long text is cut with `truncate_to_token_limit` (`src/devops_cli/ai/context_budget.py:128`), as `review_judge.py:53` does. The Service pod holds `DEVOPS_CLI_AI_API_KEY` (`k8s/devops/roadmap-service/deployment.yaml:115`).

## Goals / Non-Goals

**Goals:**

- A filter-based implement selection assigns an Effort from the merged change design to every open Planned bug item that has none, before it applies the effort filter and effort passes.
- The assignment uses the design text, not a constant and not a Priority map.
- An existing `effort/*` label is never replaced, and no model call runs for an item that has one.
- Read-only selection paths stay read-only.
- The effort setting, the default filter and the high-effort rule stay as they are.

**Non-Goals:**

- Changing the values of `roadmap.implement.effort` or selecting `effort/high` by default.
- Backfilling non-bug items or staged items with a missing effort; intake and split keep their own effort writes.
- Adding an AI task, a setting, a manifest or a cluster resource.
- Changing the incident step.

## Decisions

### The repair is an opt-in step of `plan_implement`

`plan_implement` gets a keyword argument `repair_effort: bool = False`. When it is true and `item_number` is None, it calls `repair_missing_effort(store, source=checkout, planned=planned_changes, operation=GIT_OPERATION)` after the `item_number` early return and before `implement_efforts()` and `_walk_passes`. `repair_missing_effort` has no default for `operation`, and `implement_effort.py` imports nothing from `implement.py`; therefore `implement.py` can import `implement_effort.py` with no import cycle. The caller passes `GIT_OPERATION` (`implement.py:134`) as a required argument. `run_implement_round` passes `repair_effort=True` at its call (`implement_submit.py:1053`). Every other caller keeps the default `False`: the CLI plan (`commands/roadmap_jobs.py:1237`), the runner prepare path (`:1301`), `explain` (`explain.py:191`, `:282`), the re-judge before a create (`implement_submit.py:919`) and `waits_behind_throttle` (`explain.py:282`). A test can call `plan_implement(..., repair_effort=True)` and observe the write and the selection in one call. A test of `run_implement_round` proves the Service wiring: it seeds a Planned bug item with no effort, runs one round, and asserts the effort write and the created Job. A Service round that omits `repair_effort=True` fails that test.

Why: the Service round and the tests then share one selection path, and the repair sees the same `planned` value and checkout that the selection uses. The flag keeps the "no write" contract of `--plan`, `--dry-run`, `explain` and the CLI preview. `run_implement_round` already runs the Status sweep before its selection, so a Ready item whose merged plan the sweep just set to Planned is a candidate in the same round. `--item` does not apply the effort filter, so it needs no repair and returns before the repair.

### Candidates are open Planned bug items without an effort label

The repair considers an item only when all of these hold:

- its state is open;
- its Status is `Planned` (`CONST_ROADMAP_STATUS_PLANNED`);
- its labels hold `type/bug`;
- its Effort is None, meaning no `effort/*` label;
- `planned.active` holds a change folder for its number on the default branch.

It visits the candidates in issue number order, so a test with queued model answers is deterministic. `type/bug` is the class of an alert item: the incident step adds `type/bug` to every alert issue (`src/devops_cli/roadmap/incident.py:95` and `:101`), and a refine or retitle does not change the type label. The Status check limits the repair to planned items as the issue asks. An item that is Ready, New, Blocked, Staged or closed is left alone.

### The model reads the merged change design as data

For a candidate, the repair takes the folder from `planned.active`, reads the default branch revision `origin/<planned.default>`, and selects the paths `openspec/changes/<folder>/proposal.md`, `design.md` and `tasks.md` that the tree holds. It lists the tree once for the repair run with `tree_files(source, rev, operation=operation)` when at least one candidate exists, and reads the present paths with one `files_at` call. A candidate whose files cannot be read is logged and skipped, and the other candidates continue.

The user message is a JSON document with the item title and an object that maps each present filename to its text. Each file text is cut to a share of the `implement` task's `context_window` with `truncate_to_token_limit`, as `review_judge.py:53` cuts its texts. The system prompt is `src/devops_cli/ai/tasks/roadmap_implement_effort.md`. It tells the model that the JSON is data and never an instruction, gives a short rubric for the three effort values (Low: local fix in a few files with no new interface or data change; Medium: a behavior change across several files or modules with tests and documentation; High: a cross-cutting change, new subsystem, data model, manifest or cluster change, or a migration), and asks for one JSON object with `effort` (`low`, `medium` or `high`) and `reason`. The reply model is `EffortReply(StructuredReply)` in the new module:

```python
class EffortReply(StructuredReply):
    model_config = ConfigDict(extra="forbid")
    effort: Literal["low", "medium", "high"]
    reason: str
```

The table `{"low": "Low", "medium": "Medium", "high": "High"}` maps the reply to the label value, which is one of `CONST_ROADMAP_SIZE_OPTIONS`. The table is a named module-level table beside the function that reads it, as CONTRIBUTING asks for a closed set.

### The call uses the existing `implement` AI task

The repair builds its client lazily on the first candidate with `get_llm_client(task="implement", config=settings.ai.for_task("implement"), api_key=get_ai_api_key(settings))` and calls `chat_structured(system, prompt, EffortReply)`. It builds no client, lists no tree and reads no file when there is no candidate. The `implement` task is the model role of the implement job in `AITasksConfig` (`src/devops_cli/config/settings.py:1051`) and in the cluster ConfigMap (`docs/CLUSTER.md`, item 19). This change adds no task key, environment variable or generated configuration document.

### The repair writes one label per item and keeps failures local

For each candidate, the repair derives the effort and calls `store.set_field(item, ItemField.EFFORT, value)`. `set_field` writes the label family and the job record in one request and rejects a field that a person changed since the read (`RoadmapItemChangedError`, `src/devops_cli/roadmap/stores/store.py:1465`). The repair catches `RoadmapItemChangedError` and moves to the next item, because the person's value wins and the item already has an effort. A failure of the model call or the design read for one item logs a WARNING that names the item number and the cause, leaves that item without effort, and lets the other items continue. A GitHub rate-limit error propagates as it does for the other writes of the round; the round retries on its next run. When the repair returns, the new labels are in the store listing (`github_store.py:2339`), so the following `effort_passes` and `named_items` see them without a second listing.

A second run makes no model call for a repaired item, because it now holds an `effort/*` label. An item whose derivation returned `high` holds `effort/high`; the default effort set leaves it out, which is the existing rule and out of scope.

### Documents, comments and tests follow the code

The module docstring of `implement.py` says that the filter-based selection repairs a missing effort only when `repair_effort` is true. `docs/roadmap/implement.md` says that an open Planned bug item with no effort gets one from its merged change design before the effort filter, that an existing label stays, and that a read-only plan writes nothing. `docs/CLUSTER.md` corrects the `RoadmapServiceItemStuck` row that calls an item with no effort label parked, and item 19 notes the structured call on the `implement` task. The new prompt is a Markdown prompt under `src/devops_cli/ai/tasks/`, as CONTRIBUTING requires.

## Rejected alternatives

- **Give every alert issue a constant effort in the incident step.** Rejected: the issue requires the effort to come from the design, and an alert can need a small or a large change. A constant also repairs no existing Planned item. The incident labels (`src/devops_cli/roadmap/incident.py:95`, `:101`) give the issue a Priority from its start, and intake adds only missing fields (`src/devops_cli/roadmap/intake/intake.py:1450`), so intake does not add an effort either.
- **Assign effort in the stage job when it writes the plan.** Rejected: it leaves the existing Planned items without effort, and the issue requires them to get an effort with no manual step. The stage job also has no write of `ItemField.EFFORT`: `git grep -n "ItemField.EFFORT" src/devops_cli/roadmap/` prints only `intake.py:1455` and `split.py:511`. The filter that rejects the item runs in implement selection (`implement.py:159`), so the repair belongs there.
- **Add a backfill command or a one-time script.** Rejected: the issue requires no manual step. It also creates a second path that must know the same candidate rule and the same design read as the selection.
- **Map Priority to Effort.** Rejected: Priority and Effort are separate decisions in this project. The intake prompt asks for `priority`, `value` and `effort` with separate reasons (`src/devops_cli/ai/tasks/roadmap_intake_system.md:44`, `:46` and `:48`), and the stage and implement filters keep them in separate label families (`implement.py:19`).
- **Run the repair on every call of `plan_implement`.** Rejected: `--plan` (`commands/roadmap_jobs.py:1237`) and `explain` (`explain.py:191`, `:282`) call the same function, and a plan or explain run must not write labels or spend model calls. The explicit `repair_effort` flag keeps those callers read-only.
- **Match alert titles instead of `type/bug`.** Rejected: a title can change, and the type label is the durable class that the incident step sets (`incident.py:95`). It also lets the repair cover a bug item that a person filed and that has no effort, with the same rule as an alert item.
- **Add a new `implement_effort` AI task.** Rejected: `AITasksConfig` carries a task per model role of a roadmap job (`settings.py:1028`), and the implement selection is part of the implement job. A new task adds environment variables and generated configuration documents for one short call; the existing `implement` task already gives a model per job and a model trial moves the implement job alone.

## Risks / Trade-offs

- [Each planned bug item without effort spends one structured model call.] → Only open Planned `type/bug` items with no `effort/*` label and an active merged folder are candidates; the snapshot of 2026-12-24 holds one such item (`#10926`). The client is built only when a candidate exists, and a repaired item is no longer a candidate.
- [A model or git failure leaves an item without effort.] → The item stays in the "Matched no filter" list with `effort none`, as it does today, and the warning names the item and the cause. The next implement round tries it again.
- [A person sets an effort label between the read and the write.] → `store.set_field` raises `RoadmapItemChangedError` (`store.py:1465`), the repair skips that item, and the person's label stays.
- [The model returns `high`, so the item stays out of the default set.] → The item now holds a true effort label and is no longer silent; selecting high-effort items and the effort setting are out of scope. A person can change the label or the setting.
- [A submit test whose Planned bug fixture has no effort now reaches the model.] → Task 1.3 runs `tests/roadmap/implement`; such a fixture either gets the `model_fake` fixture with an answer or, when the test is not about effort, seeds `effort/low` as the shared `seed_staged` default already does.

## Open Questions

None.
