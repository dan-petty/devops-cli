# Proposal: End repair rounds on a verification command that cannot pass

## Why

The implement job spent about 4.6 million input tokens on `uv run devops ci docs` in dan-petty/homelab#353 and about 31.6 million in group 3 of homelab#361 (#7983). The command fails on the unchanged default branch of that repository, so no repair round can pass it. The repository declares no toolchain, so its preset is `neutral`, which has no documents check. A plan can name the check of another preset, and the job ran it only after the model did its work. In homelab#361 the agent saw the failure on the unchanged files and asked to amend the plan, and the stop came after the 7th attempt.

## What Changes

- Before the first step, the job runs on the base commit each verification command of an open group that is the documents check of a toolchain preset that the repository does not declare.
- When such a command exits 1, the item stops with the class `plan_defect`. The run makes no model request and pushes nothing. The class has no retry on a new runner image.
- A command that passes runs again in its step, and its repair rounds stay.
- A turn of a group step that leaves a verification command failing and ends with a plan request ends the repair rounds. The job judges the request at once.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-implement-job/stops`: a stop before the first step for an undeclared documents check that fails on the base.
- `roadmap-implement-step/exit-checks`: a plan request ends the repair rounds of a verification command.

## Impact

- `src/devops_cli/roadmap/toolchains.py`
- `src/devops_cli/roadmap/implement/implement_run.py`
- `src/devops_cli/roadmap/implement/implement_step.py`
- `src/devops_cli/lang/en/messages.py`
- `tests/roadmap/implement/test_roadmap_implement_base_checks.py`
- `docs/ROADMAP_WORKFLOW.md`
- `docs/roadmap/implement.md`

A run of a `neutral`, `python` or `shell` repository whose plan names the check runs it one more time. A plan whose work is to make that check pass in such a repository stops, and it must name another command.

## Feasibility

On 2026-12-01, `dan-petty/homelab` at commit `015abe4` held 21 active changes, and the `tasks.md` of 11 of them named `uv run devops ci docs`. It held no `.devops/roadmap.toml`. `uv run devops ci docs` exited 1 there on the unchanged default branch. Of the 58 different `grep` verification commands of those plans, 51 failed on the same commit, because their change must satisfy them. The trace of homelab#361 holds 7 attempts of group 3 that each failed on `uv run devops ci docs`, and groups 1 and 2 of that item passed, so a new run of it starts from a branch with work.

## Existing Tool Considered

No open tool knows which command of a plan a repository promises to keep green. The preset table of `toolchains.py` holds that fact. The change adds about 80 lines of product code and 250 lines of tests, for about 600,000 tokens and 1.5 hours. It deletes no internal code.
