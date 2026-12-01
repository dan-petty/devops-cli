# Proposal: Write the documents check of the target toolchain preset in a plan

## Why

The stage job writes `uv run devops ci docs` into the plan of each target repository (#7985). A repository with no `.devops/roadmap.toml` has the `neutral` preset, which declares no documents check. Since #7983 the implement job stops such an item before the first model request with the class `plan_defect`. dan-petty/danielpetty.com#149 stopped so on 2026-12-01.

## What Changes

- The planner resolves the toolchain preset of the staged commit. A documents task holds the `Verification:` line of the `docs_verification` of that preset, and no such line when the preset declares none.
- The planner request, the inputs of the stage agent and the scaffold take the same command. The two stage prompts name no fixed documents command.
- The form check refuses the documents check of another preset as the `verify` command of a group. The recheck from a base, which checks a plan of the stage agent, refuses it on each `Verification:` line of `tasks.md`.
- The mechanical rewrite adds the check of the preset only.
- The split and the amendment rule of the implement job follow the same preset.
- The plan reader keeps the whole text of a documents task.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-stage/task-groups`: the documents check of a plan follows the toolchain preset.
- `roadmap-plan-recheck`: the rewrite adds the documents check of the preset only.
- `roadmap-plan-amendment`: an amendment adds no documents check that the preset does not declare.

## Impact

- `src/devops_cli/roadmap/stage/`: `stage.py`, `stage_change.py`, `stage_form.py`, `stage_request.py`, `stage_job_phases.py`, `stage_held.py`, `plan_drift.py`, `stage_eval_run.py`
- `src/devops_cli/roadmap/`: `plan_check.py`, `plan_recheck.py`, `plan_branches.py`, `plan_rewrite.py`, `plan_read.py`, `toolchains.py`
- `src/devops_cli/roadmap/implement/`: `implement_run.py`, `implement_amend.py`
- `src/devops_cli/openspec/scaffold.py`, `src/devops_cli/lang/en/messages.py`
- `src/devops_cli/ai/tasks/roadmap_stage_change.md`, `roadmap_stage_coder.md`
- `docs/roadmap/stage.md`, `plan-check.md`, `plan-recheck.md`, `docs/ROADMAP_WORKFLOW.md`

The plan of a `devops-cli` repository does not change. An open plan of another repository that gives the check as the `verify` of a group fails the form check, so `plan-drift` can label it and the stage job can replace its draft. A documents task line of an existing plan is not judged. The change edits no plan, and the stop rule of #7983 stays.

## Feasibility

The premise holds at commit `acbf48b5b`. The message `stage_task_documents` of `src/devops_cli/lang/en/messages.py` held `uv run devops ci docs` as a fixed text, `_DOCS_COMMAND` of `src/devops_cli/roadmap/plan_rewrite.py` and `scaffold_tasks` of `src/devops_cli/openspec/scaffold.py` held it too, and both stage prompts gave it as an example. No module under `src/devops_cli/roadmap/stage/` called `resolve_profile`. `NEUTRAL_PRESET` of `src/devops_cli/roadmap/toolchains.py` sets `docs_verification` to `None`. Before the change, the new tests of a `neutral` repository failed because the plan of each path held the command.

`devops openspec new` runs by hand, not in a job. Each line of its scaffold holds the marker that `devops openspec check` refuses, so this change leaves it as it is.

## Existing Tool Considered

No open tool knows which check a target repository declares. The preset table of `toolchains.py` holds that fact, and `undeclared_docs_checks` of #7983 already judges a command by it, so the change reuses both. The alternatives check of the issue found no tool: Copier and OpenSpec read no preset of a repository. The change adds about 200 lines of product code and 350 lines of tests, for about 400,000 tokens and 2 hours.
