# Proposal: #4645

## Why
The implement prompt hardcoded a repository-specific list of pre-commit hooks and gate tools (`ruff`, `ast-grep`) rather than reading the trusted `.pre-commit-config.yaml` from the base commit or respecting non-`ruff-mypy` toolchain presets.

## What Changes
- Add `hook_ids()` in `src/devops_cli/roadmap/implement/implement_hooks.py` to extract hook IDs from the trusted `.pre-commit-config.yaml`, omitting any hooks in `HOOK_PROGRAMS` whose binary is absent on `PATH`.
- Add `hooks_sentence()`, `step_checks()`, and optional `hooks` / `preset` parameters to `step_instructions()` and `build_step_inputs()` in `src/devops_cli/roadmap/implement/implement_step.py`, passing `hooks` from `run_step()` before measuring token count.
- Update `src/devops_cli/ai/tasks/roadmap_implement_step.md` to render `{{hooks}}` and `{{step_checks}}` via Jinja context.

## Capabilities

### Modified Capabilities
- `roadmap-implement-step`: Render trusted base-commit pre-commit hook IDs (or state that there are no hooks, omitting `ruff` and `ast-grep` when none apply) into `roadmap_implement_step.md`.

## Impact
- Implement jobs now tell the agent exactly which hooks run for the target repository without exposing checkout edits or hardcoding `devops-cli`-specific tools on hookless or neutral repositories.

## Feasibility
Confirmed against `src/devops_cli/roadmap/implement/implement_hooks.py`, `src/devops_cli/roadmap/implement/implement_step.py`, `src/devops_cli/roadmap/runner_tools.py`, and `src/devops_cli/ai/tasks/roadmap_implement_step.md`.

## Existing Tool Considered
`nickderobertis/allowlister` (MIT, partly): checked per-project allowlists, but does not parse `pre-commit` YAML configs from a base commit, filter against `HOOK_PROGRAMS`, or render Jinja prompt sentences (~40 lines in-repo).
