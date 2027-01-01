# Design

## Context

The step `fix-checks` runs its repair on the phases `prepare`, `agent` and `publish`
(`src/devops_cli/roadmap/steps/fix_checks_phases.py`). `prepare` judges the round and writes the
inputs of the agent; `agent` runs the model on the failed check in a clone; `publish` applies the
patch of the agent in a new repository and pushes one commit of the bot. One code path serves a
plan draft and a delivery draft of the item. `_task` of `fix_checks_phases.py:360-370` picks
`agent_task_review` or `agent_task_check` by the name of the check, and
`_refusals` of `src/devops_cli/roadmap/phases/publish.py:198-216` names no plan file.

The stage job holds the rule of a plan path in `_PLAN_FILES`, `_SPEC_FILE` and `_plan_texts` of
`src/devops_cli/roadmap/stage/stage_job_phases.py:1173-1252`, with the message
`stage_publish_path_refused` of `src/devops_cli/lang/en/messages.py:4758`. `_target` of
`fix_checks_phases.py:555` already decides whether the pull request holds a plan, with
`kind_of(facts.item, facts.pull, status.title) is DraftKind.STAGE_PLAN`.

## Goals / Non-Goals

**Goals:**

- A plan draft gives the fix-checks agent a task that keeps the patch inside the change folder.
- `publish` of a plan draft refuses a patch that changes a file outside the plan and names it in the
  reason, with no push.
- One rule names the files of a plan, for the stage job and the fix round.

**Non-Goals:**

- No change to the fix round of a delivery draft.
- No change to `publish_patch` of the delivery publish (`roadmap/phases/publish.py` of the implement
  job passes no plan folder, so its refusals stay as they are).
- No second list of plan files, no new setting, no workflow change, no dependency.

## Decisions

### The kind of the pull request travels in the inputs and the state

`prepare_round` (`fix_checks_phases.py:263-316`) has the item, the pull request number, the title
and the checkout. It computes the kind with
`kind_of(facts.item, facts.pull, facts.status.title) is DraftKind.STAGE_PLAN`, as `_target` at
`fix_checks_phases.py:555` does, and writes:

- `AgentInput.kind: DraftKind` (required, no default), so `_task` reads it with no GitHub call and
  no title.
- `FixState.plan_folder: str | None` and `JudgedRound.plan_folder: str | None`, the change folder of
  the plan in the checkout of `prepare`, or `None` for a delivery draft. `_judged_from_state`
  (`fix_checks_phases.py:682-717`) passes the value from the state file on.

The change folder is the one that `plan_change_folder` locates in the clone: the directory
`openspec/changes/<item>-*` of the clone, which `_find_change_dir` of
`src/devops_cli/roadmap/phases/rebase.py:89-97` already locates for the plan scope. A plan draft
whose clone holds no such folder gets the empty text, and not `None`: the plan-path rule then
refuses each changed path, because a plan that the clone does not hold cannot be repaired. `None`
means that the pull request is no plan draft, and the plan-path rule does not run.

`_task` returns `agent_task_plan` when `inputs.kind is DraftKind.STAGE_PLAN`, whichever check the
round repairs, and the current text for every other kind. A delivery draft is the current behavior:
`kind_of` gives `DraftKind.IMPLEMENT` for it, as the `draft` fixture of
`tests/roadmap/steps/test_roadmap_step_fix_checks_repair.py` shows (a bot draft on the staged branch
whose title names no plan).

### One plan-path rule in `roadmap/plan_files.py`

A new module `src/devops_cli/roadmap/plan_files.py` holds:

- `PLAN_FILES` (`".openspec.yaml"`, `"proposal.md"`, `"design.md"`, `"tasks.md"`) and `SPEC_FILE`,
  moved from `stage_job_phases.py:1174-1179`.
- `is_plan_file(name: str) -> bool`, the test of the name relative to the change folder: a member of
  `PLAN_FILES` or a path of `SPEC_FILE`.
- `plan_path_refused(path: str, folder: str) -> str`, the reason
  `stage_publish_path_refused.format(path=..., folder=folder)`, or empty when `path` is a file of
  the plan of `folder`. An empty `folder` refuses every path, since no file is a file of the plan of
  a folder that the clone does not hold.
- `plan_change_folder(root: Path, item: int) -> str`, the change folder `openspec/changes/<item>-*`
  of the directories of the clone `root`, or empty.

`_plan_texts` of the stage job keeps its mode and UTF-8 checks and calls `plan_path_refused`, so the
stage job refuses the same paths as before with the same message. `_refusals` of
`roadmap/phases/publish.py` takes the plan folder of `PublishTarget` and adds
`plan_path_refused(change.path, plan_folder)` for each change when `plan_folder` is not `None`.

`PublishTarget` gains `plan_folder: str | None = None`. `_target` sets it to
`judged.plan_folder` when the draft is a plan, else leaves it `None`. `_push` passes
`judged.plan_folder` to `_target`. The refusal raises `PublishRefusedError` in
`_commit` of `roadmap/phases/publish.py:249`, before the commit and the push, and `_push` of
`fix_checks_phases.py:597-599` turns it into the report `STOPPED` with that reason.

### The task text of a plan draft

One new message `agent_task_plan` of `src/devops_cli/lang/en/messages.py`, with the placeholders
`{number}`, `{repo}`, `{default}`, `{check}` and `{log}`: the pull request of the issue holds only a
plan, the change folder is the plan, the agent changes only `proposal.md`, `design.md`, `tasks.md`
and the spec deltas of that folder, and it implements nothing, ticks no task and archives nothing.
`_task` gives it the same `log` and `comments` as the other two tasks.

## Rejected alternatives

- **Infer the plan from the name of the check.** Rejected: `REVIEW_FIX_CHECK` occurs for a plan draft
  and for a delivery draft (`src/devops_cli/roadmap/steps/fix_checks.py:616` uses the same
  `kind_of` test on the review path), so the check name does not name the kind of the draft.
- **Read the title of the pull request in `_task`.** Rejected: the agent phase makes no GitHub call
  (`src/devops_cli/roadmap/steps/fix_checks_phases.py` module text, "The agent phase needs no
  network git call"), and `AgentInput` holds no title.
- **A fix-round allowlist of plan files.** Rejected: it is a second list beside
  `stage_job_phases.py:1174-1179`, which drifts from the stage rule and contradicts the proposed
  solution of #12415.
- **Refuse the round in `prepare` when the plan draft has no change folder.** Rejected: the round
  then pushes nothing and stops with no repair on the pull request, and a patch that changes only
  files of a change folder that the clone does not hold cannot be a repair of the plan anyway; the
  refusal of each path in `publish` gives the same end with the name of the path in the reason.
- **Change the fix round of a delivery draft too.** Rejected: #12415 asks to keep it.

## Risks / Trade-offs

- A plan round whose agent rewrites a file outside the change folder now ends `STOPPED` with no
  push, so the pull request keeps its failing checks until a later round. The reason names the file,
  and the comment of the round does not name a file for a round that pushed nothing.
- Pin the plan folder from `prepare` in the state file: a branch whose change folder is renamed
  between `prepare` and `publish` lets the patch into the folder that `prepare` read and refuses the
  new name. The lease on the judged head forbids a moved head, so only a patch of the same head can
  meet it.

## Open questions

None. The round that a plan draft needs after the refusal, a plan that the agent cannot repair, is
the stop that the watch row already gives a round with no repair (`docs/ROADMAP_WORKFLOW.md`).
