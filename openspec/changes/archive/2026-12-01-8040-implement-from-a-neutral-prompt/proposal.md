# Proposal: #8040

## Summary

Run one agent with a neutral prompt and check its work with the hooks of the repository only.

## Why

The implement job and the model fix of the fix-checks job put checks of devops-cli between the agent and the repository (#8040): toolchain presets, verification commands, `ruff` and `mypy` step gates, a test form check, a fail-to-pass replay, scoped checks, a strength check and `devops docs generate`. In other repositories these stop items that a person can build, as the build of `dan-petty/homelab#583` showed (#8021). By the owner decisions of 2026-12-01, a job gives the agent a prompt in a checkout of an up-to-date issue branch with `pre-commit` installed, the hooks of the repository run after the agent, and the pull request CI is the authority.

## What Changes

- One module, `roadmap/phases/agent.py`, runs one stock `Coder` for the implement job and for the model fix of fix-checks, with a project-neutral prompt, a warning for a repository with no hook configuration, `Makefile` or standard target, `pre-commit install --install-hooks` in the agent phase only, and the `pre-commit` and `pre-push` stages of the default branch configuration, with repair rounds in the same conversation.
- `openspec validate` and the `## Dependencies` section replace the plan reader gates in the selection of the implement job. `tasks.md` needs no numbered group.
- `publish` pushes one patch as one commit. The workflow allowlist comes from the code spans of the merged `tasks.md`.
- The plans of #3429 (the `check_proposal` plan gate) and #7986 (a failure class for a spent verification command) plan code that this change deletes, and each one rewrites a requirement that this change rewrites. This change folds them in and removes their change folders, as `devops openspec check` asks (overlap).
- **BREAKING**: the step loop, the plan amendments, the group split, the premise return, the model ladder, the token budgets and time limits of a step and an item, the trace, `devops roadmap implement --group`, `devops roadmap eval implement`, `eval harbor`, `explain --trace`, the toolchain presets, `[project] toolchain`, tier 1 and the scope check of fix-checks, the eval-score readiness rule, the checkout bootstrap of `runner_tools.py`, the stage test-selection gate and the settings, messages, metrics, panels and tests of these go.

## Capabilities

### New Capabilities

- `roadmap-implement-job/agent`: the one agent run and its checks.

### Modified Capabilities

- `roadmap-implement-job/*`, `roadmap-implement-runner`, `roadmap-implement-step/*`, `roadmap-fix-checks`, `roadmap-fix-conflict`, `roadmap-phases`, `roadmap-explain`, `roadmap-follow`, `roadmap-inbox`, `roadmap-failure-taxonomy`, `roadmap-tool-registry`, `roadmap-tool-errors`, `decision-workflows`, `metric-instruments`, `toolchain-preset` and the other capabilities of the spec deltas.
- Removed: `roadmap-eval-implement`, `roadmap-plan-amendment`.

## Impact

- A config that sets `ai.tasks.implement_split` fails to load, because `ai.tasks` refuses an unknown key. A person removes it from each live ConfigMap and override before the new image runs ([Go-live check](../../../../docs/CLUSTER.md#go-live-check)). The other removed keys are ignored.
- The Job pushes nothing of a stopped run.
- The `harbor` dependency leaves the project.
- The change fits one pull request.

## Feasibility

- `uv run python -c "from pydantic_ai_harness.coder import Coder"` with pydantic-ai-harness 0.77.0: `Coder(autonomy="max", repo_context=True, sub_agents=False)` runs on `LocalWorkspace(<checkout>, env=<env>)`, whose docstring says that nothing else from the process environment reaches commands.
- `openspec validate <change> --type change` passed on all 26 active changes of the repository, with and without `--strict`, so the selection uses the plain form.
- A run of the stock agent over a temporary git repository with a scripted model passed the new tests (`tests/roadmap/phases/test_roadmap_phase_agent.py`).

## Existing Tool Considered

Used: the stock `Coder` of pydantic-ai-harness, `pre-commit` and the `openspec` CLI. The change builds no tool: the new module only passes the task, runs `pre-commit` and reports. It deletes `roadmap/implement/implement_{step,run,amend,strength,scoped_ci,base_replay,test_form,test_names,strategy,strays,fix_scope,limits,broker,shell,output_cap,tool_log,trace,eval*,comments,disk,hooks}.py`, `roadmap/implement/harbor/`, `roadmap/toolchains.py`, `roadmap/step_commit.py`, `roadmap/steps/fix_checks_{cause,repair}.py` and `roadmap/stage/stage_scoped_tests.py`.
