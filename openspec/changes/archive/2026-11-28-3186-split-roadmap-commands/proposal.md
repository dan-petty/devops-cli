# Proposal: #3186

## Why
Issue #3186 notes that `src/devops_cli/commands/roadmap.py` holds all top-level roadmap CLI commands in a single module (1,701 lines), mixing pipeline job commands, item operations, and sub-app registration, while `HELP.roadmap.app` does not mention the plan and implement pipeline. Meanwhile, `eval`, `review`, and `step` already live in their own modules (`roadmap_eval*.py`, `roadmap_review.py`, `roadmap_step*.py`).

## What Changes
- Move shared roadmap CLI helpers (`RepoOption`, `RefOption`, `_exit_on_failure`, `_target`, `_open_store`, `_one_mode`, `_refuse`) into `src/devops_cli/commands/roadmap_shared.py`.
- Move pipeline job commands (`intake`, `refine`, `alternatives`, `retitle`, `consolidate`, `stage`, `run`, `implement`, `repair`) and their private helpers into `src/devops_cli/commands/roadmap_jobs.py`.
- Move item commands (`plan-check`, `plan-recheck`, `explain`, `follow`, `inbox`, `registries`, `return`, `claim`, `release`) and their private helpers into `src/devops_cli/commands/roadmap_items.py`.
- Keep `src/devops_cli/commands/roadmap.py` as the entry point that creates `app`, registers all job and item commands and the `eval`, `review`, and `step` sub-apps, and re-exports `run_cmd`, `registries_cmd`, and `run_roadmap_command`.
- Update `HELP.roadmap.app` in `src/devops_cli/lang/en/help.py` so the group help names the plan and implement pipeline, and regenerate CLI documentation (`uv run devops docs generate`).
- Update `tests/roadmap/implement/test_roadmap_implement_outside.py` patch targets and add `tests/commands/test_roadmap_split.py`.

## Capabilities
- `roadmap-command-help`: update the roadmap group help text to name the plan and implement pipeline, and verify the split module layout.

## Impact
- Fits in one pull request.
- Preserves all command names, options, defaults, behavior, and `app.registered_commands` / `app.registered_groups` structure while updating `HELP.roadmap.app` and `docs/commands/roadmap.md`.

## Feasibility
Confirmed against the codebase on `origin/main`:
- All blockers listed in #3186 (`#3011`, `#3015`, `#3017`, `#3019`, `#3182`) are closed.
- `src/devops_cli/commands/roadmap.py` is 1,701 lines and defines all 18 top-level commands inline.
- `HELP.roadmap.app` (`src/devops_cli/lang/en/help.py:1642-1645`) reads `"Read and write the roadmap on GitHub, its source of truth: issues, their labels and milestones."` and does not name the plan and implement pipeline.
- `tests/roadmap/implement/test_roadmap_implement_outside.py:139,371` patches `get_repo_origin_name` and `is_dry_run` on `devops_cli.commands.roadmap`, which must point to `roadmap_shared` and `roadmap_jobs` after the move.

## Existing Tool Considered
No open, maintained tool splits a Typer command module into job, item, and shared modules while preserving command signatures and decorators. The move is mechanical (~60k tokens, ~3 hours estimated in #3186) and leaves no custom runtime framework behind.
