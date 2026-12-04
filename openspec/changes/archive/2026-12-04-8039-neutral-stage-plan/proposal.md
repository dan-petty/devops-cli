# Proposal: #8039

## Summary

Plan from a neutral prompt and check the plan with `openspec validate --strict` only. Delete the legacy stage planner and every plan-shape gate that rejects a plan which passes `openspec validate`.

## Why

The stage job treats each target repository as devops-cli (#8039). Its prompt and its form checks need each `verify` command to start with `uv run devops`, refuse `uv run pytest`, assume `src/devops_cli/` and add `uv run devops ci docs` to documents tasks. Plans for other repositories fail or need a manual repair (#7985 records 11 of 21 active plans of `dan-petty/homelab`; #8021 records the stop of `dan-petty/homelab#583`). By the owner decisions of 2026-12-01, a job gives the agent a prompt that states the purpose and the wanted result, in a checkout of an up-to-date issue branch with `pre-commit` installed. Plans are OpenSpec changes, and only `openspec validate` checks them. A repository with no Makefile, or without the standard make targets, gets a warning and the run continues. The implement job already works this way (#8040).

The stage Job runs as three containers (`prepare`, `agent`, `publish`; #6814). Its agent phase and its publish step still use the devops-cli prompt and 18 plan-shape gates. The legacy planner of `stage.py`, which only the value `all` of `--phase`, the round mode of `devops roadmap stage` and the eval commands reach, still holds a second copy of the prompt and of the gates.

## What Changes

- The agent phase runs one neutral prompt. The prompt names `AGENTS.md`, `README.md` and `CONTRIBUTING.md`, tells the agent to run the setup commands that they name (no setup command is no error) and to use `openspec status` and `openspec instructions`. It tells the agent that an INFO line of `openspec validate --strict` is a fault, because `validate_change` refuses it (#3482). It names no devops-cli command, path or module.
- Before the model runs, the agent phase checks the issue branch at the base commit and `pre-commit --version`.
- It installs the hooks from the trusted copy of the configuration, with the environment of the agent shell.
- It logs the `repository_warnings` text for a missing Makefile or a missing standard target. The run does not fail for a warning.
- A fault of this setup, such as a missing `pre-commit`, ends the phase as `setup`. `publish` records it with the class `ci_infra`, and it does not count toward `plan_defect_limit`. A `ci_infra` end of the agent run counts as before.
- The one check of the agent and of publish is `openspec validate <change> --strict` (`validate_change`). Publish keeps its security controls: the path, file mode, UTF-8, secret, date, link and workflow refusals and the lease push.
- The plan title and body are fixed text: `docs(spec): plan #N <summary>` and `Plans #N` with `Change: <folder>`. The file `PLAN_PULL_REQUEST.md` and its read go.
- **BREAKING**: these go.
  - The legacy planner (`_Planner`, `plan_stage`, `revise_plan`, `run_stage_job`), `--phase all` and the round mode of `devops roadmap stage`.
  - The toolbox, the stage tools, the 18 gates, `stage_form.py` and `check_proposal`.
  - The step group measure and the budget stop.
  - The row and step `fix-plan`, the row `plan_drift` and the label `verdict/fix-plan`.
  - The job `Plan Check` and the commands `plan-check` and `plan-recheck`.
  - The stage evals (`eval stage`, `eval screen`, `eval verify`) with their golden set.
  - The decision point `stage.verify_screen` and the `STAGE_EVAL` blocker of `devops pr ready`.
  - The 13 legacy `roadmap.stage` fields, and the settings, messages, metrics, panels, documents and tests of these.
- The implement job, the review step, plan drift and the held check read a plan with `openspec validate` only. A plan with no `design.md`, no `Reads` or `Changes` lines and tasks that run `make test` is a valid plan. A plan with no `Changes` line has an empty change set and runs alone in `implement_parallel`.
- A plan pull request with a failed check or a conflict gets the fixes `fix-checks` and `fix-conflict` like a delivery. The step `fix-plan` no longer repairs a plan text.
- The planner sandbox (`cronjob-planner-run.yaml`, its network policy, the planner variable of the admission policy, `PLANNER_TEMPLATE`, ADR 0018) becomes dead, but it is cluster policy with a spec. It leaves in a separate issue after this change rolls.
- The spec delta of this folder holds the new requirements.
  - The REMOVED and MODIFIED lists come from a scratch script in stage 6, so that they match the tree that the last commit leaves.
  - They cover about 550 requirements of 17 `roadmap-stage` capabilities and of `roadmap-stage-findings`, `roadmap-plan-check`, `roadmap-plan-recheck`, `roadmap-plan-drift`, `roadmap-stage-eval`, `roadmap-implement-step` and the fix-plan specs.
  - They also cover about 68 requirements of about 48 other capabilities.

## Capabilities

### New Capabilities

None. The new requirements extend `roadmap-stage/phases`.

### Modified Capabilities

- `roadmap-stage/phases`, `returns`, `spec-delta`, `selection`, `ready`, `job`, `context`, `premise`, `scaffold`, and about 39 other capabilities that name a deleted gate, row, command, label or setting.
- Removed (with `retire_capabilities: true`): the capabilities that lose their last requirement.

## Impact

- Done first and rolled before this change merges: the change 8217 removes from both ConfigMaps the keys that sit in strict sections (`ai.tasks.stage_review`, `fix_plan`, `fix_plan_review` and the decision point `stage.verify_screen`) and the 13 legacy `roadmap.stage` keys. An image that stops declaring a strict key crash-loops while the live ConfigMap holds it. The legacy `roadmap.stage` keys do not crash the Service, because the model ignores them.
- Accepted limit: an INFO line of `openspec validate --strict` is a refusal. The cost is a longer agent run when the tool reports INFO.
- Accepted limit: `devops openspec check` still runs in CI and in `pre-commit` on a plan pull request of devops-cli. A plan that passes only `openspec validate` can fail its length, overlap or marker check. The fix `fix-checks` repairs it.
- The stage agent container sits at 96 percent of its 2Gi limit (peak 1969 Mi). The hook install and the setup commands can need more. The change keeps the resources and raises them in a separate commit only if the live proof shows an out-of-memory kill.
- Plan pull requests that exist today keep their change folders. Each kept reader is looser than the reader that it replaces.
- Records that a removed enum member names (`fix_plan.*` record keys, the row name `fix-plan`, the job result `fix_plan`) stay readable.
- The change fits one pull request. It has six stages of commits, and each stage leaves the tree green. The rebase on the default branch happens at the start and the end of each stage.

## Feasibility

- `devops gh issue view 6814`: the issue is closed and the three-container Job is merged, and its agent phase runs the phased `Coder` path. The first claim of the old body (the Job runs the legacy planner) no longer holds.
- `git grep` of `src/devops_cli/roadmap/stage/stage.py`: `_Planner` imports `plan_check` (line 190), and `run.py` and `commands/roadmap_step_fix_plan.py` import the toolbox. The two groups import each other, so the stages delete `fix_plan`, `plan_drift` and the label first, then the planner, then publish, then the readers, then the gates. The import check of each stage proves the order.
- `src/devops_cli/roadmap/phases/agent.py:228` `repository_warnings` and `CONST_ROADMAP_IMPLEMENT_MAKE_TARGETS` already warn for the implement job, so the stage job reuses them.
- The `stage_validate.py` module doc (lines 6 to 9) says that an INFO line is how OpenSpec reports a delta that archive refuses with exit 0. A check of the exit code alone would publish plans that fail at the closing pull request.
- `openspec archive --help` and `change-metadata.js` of the installed OpenSpec 2.2.0 read the marker `retire_capabilities` and use it to retire a capability that loses its last requirement. The repository archive of 8040 and five more changes uses the marker. The pin 2.3.0 of `package.json` is not installed here, so the stage 6 archive run checks it.
- The `kubectl` read of the ConfigMaps on 2026-12-03 still found removed keys, so the change 8217 has merged and not rolled. The main pull request waits for the roll (see Rollout).
- Not checked: egress of the agent container to hook registries, the write access of the hook cache in the stage pod, the OpenSpec version of the runner image, `tests/module_durations.json`, and the effect of `roadmap/mcp.py` on `deptry` and `uv.lock`. Stage 1 and stage 2 check them.

## Existing Tool Considered

Used: the open `openspec` CLI (Fission-AI/OpenSpec, MIT; ADR 0010) for the one plan-shape check, `openspec validate --strict`; `pre-commit` for the hook setup and the hook run; the stock `Coder` agent that the stage agent phase already uses. The change builds no new plan checker, linter or retry. It deletes: `stage_form.py` (`form_problems`, `is_valid_verify`, `_manifest_verify_problems`), `check_gates` and the 18 gates of `stage_change.py`, the `_Planner` of `stage.py`, `plan_check.py`, `plan_recheck.py`, `plan_branches.py`, `plan_rewrite.py`, `plan_phrases.py`, `plan_drift.py`, `steps/fix_plan.py`, the stage toolbox and tools, the stage evals, the job `Plan Check`. The estimate of the deleted lines is 40 000 to 50 000 (unverified: no tool counts it before the build). OpenSpec lacks a check of the `verify` command of one repository, which is the wanted behavior: a plan keeps the commands of its own repository.

## Rollout

- A person merges the change 8217 first. The release rolls (Argo CD). A person checks, read only, that `kubectl -n devops get cm devops-cli-config devops-cli-config-sandbox -o json | jq -r '.items[].data|tostring' | grep -c -E 'stage_review|fix_plan|stage\.verify_screen|gate_returns|gate_return_extensions|verify_repair_rounds'` prints 0 and that the `targetRevision` of the Application `devops` equals the release tag.
- Only then does a person mark this pull request ready and merge it (AW-T7).
