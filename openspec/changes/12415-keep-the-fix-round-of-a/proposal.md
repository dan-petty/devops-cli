# Proposal

## Why

The fix round of a plan pull request can write the code, the tests and the documents of the whole
change, tick each task and archive the change. The pull request then holds a delivery while GitHub
and the record of the item call it a plan: the check `Semantic PR title` fails because a `docs`
title names no runtime code, and no commit repairs that check. A merge with the plan title and body
would close no item and start no release. Issue #12415 reports the incident on #12411.

## What Changes

- The fix-checks agent gets a task of its own when the pull request holds a plan
  (`DraftKind.STAGE_PLAN`). The task says that the pull request holds only a plan, that the agent
  changes only the files of the change folder, and that it implements nothing, ticks no task and
  archives nothing. A delivery draft keeps its task.
- `publish` of the fix round refuses a patch of a plan draft that changes a file outside the plan,
  pushes nothing and names the file in the reason. The rule is the one that the stage job already
  holds, in one shared function and not in a second list of plan files.
- `prepare` records the kind of the pull request and the change folder of the plan in the inputs of
  the agent and in the state file, so the agent phase and a separate `publish` phase read both.
- The document `docs/ROADMAP_WORKFLOW.md` says that the fix round of a plan draft changes only the
  change folder.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-fix-checks`: the fix-checks step gains the plan-only agent task of a plan draft, the
  refusal of a plan-draft patch outside the change folder, and one plan-path rule shared with the
  stage job.

## Impact

- `src/devops_cli/roadmap/steps/fix_checks_phases.py`: `AgentInput.kind`, `FixState.plan_folder`,
  `JudgedRound.plan_folder`, `prepare_round`, `_task`, `_target`, `_push`, `_judged_from_state`.
- `src/devops_cli/roadmap/phases/publish.py`: `PublishTarget.plan_folder` and `_refusals`.
- `src/devops_cli/roadmap/plan_files.py`: the one plan-path rule (`is_plan_file`,
  `plan_path_refused`, `plan_change_folder`), which `src/devops_cli/roadmap/stage/stage_job_phases.py`
  also uses in place of its private `_PLAN_FILES`, `_SPEC_FILE` and the path test of `_plan_texts`.
- `src/devops_cli/lang/en/messages.py`: the new task text `agent_task_plan`.
- `docs/ROADMAP_WORKFLOW.md`: the fix round of a plan draft.
- No setting, no manifest, no workflow and no dependency changes.

The change fits one pull request.

## Feasibility

**Premise verdict:** holds

The premise holds against the source at `main`:

- `uv run python -c "from devops_cli.lang import MESSAGES;
  print(MESSAGES.roadmap.agent_task_review)"` prints the review task of
  `src/devops_cli/lang/en/messages.py:3948`, which names no plan.
- `_task` of `src/devops_cli/roadmap/steps/fix_checks_phases.py:360-370` selects
  `agent_task_review` or `agent_task_check` by the name of the check only, so a plan draft and a
  delivery draft get the same text.
- `_refusals` of `src/devops_cli/roadmap/phases/publish.py:198-216` refuses a link, a gitlink,
  `.gitmodules`, `.brain/` and a workflow file that the plan does not name, and no path outside a
  plan: a fix round of a plan draft writes `src/devops_cli/roadmap/phases/publish.py` now.
- The rule to reuse exists: `_PLAN_FILES`, `_SPEC_FILE` and `_plan_texts` of
  `src/devops_cli/roadmap/stage/stage_job_phases.py:1173-1252`.
- `_target` of `src/devops_cli/roadmap/steps/fix_checks_phases.py:555` already reads
  `kind_of(...) is DraftKind.STAGE_PLAN`, so the fix round already knows the plan draft.

## Existing Tool Considered

None covers this need. The alternatives check of #12415 records the verdict `none`: the need is the
internal agent task text and the publish rule of this repository's two kinds of pull request. The
change adds no dependency and uses the plan-path rule that `stage_job_phases.py` already holds. It
deletes the private copy of that rule (`_PLAN_FILES`, `_SPEC_FILE`) and moves it into
`src/devops_cli/roadmap/plan_files.py`, so one rule names the files of a plan. Building it costs
about 10 minutes of agent time: one 30-line module, one task message and two call sites.
