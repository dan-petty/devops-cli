# Proposal

## Why

The implement Job stops at its hooks step with class `ci_infra` for a repository that has `.pre-commit-config.yaml` and no `uv.lock`, because the step runs `uv run --frozen pre-commit` and `--frozen` needs the lock file (#7926). Each build in `dan-petty/vibes` stops there.

## What Changes

- A checkout with `uv.lock` keeps `uv run --frozen pre-commit`. A checkout with no `uv.lock` gets the `pre-commit` on PATH.
- `RUNNER_TOOLS` names `pre-commit` as a tool of the devtools image, so the smoke test of the runner image fails when the image holds no `pre-commit`.
- `scoped_checks` takes the checkout, so the pre-push check uses the same command.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-implement-runner`: The hook commands of a Job lock nothing

## Impact

- Code: `src/devops_cli/roadmap/implement/implement_hooks.py`, `src/devops_cli/roadmap/implement/implement_scoped_ci.py`, `src/devops_cli/roadmap/implement/implement_run.py`, `src/devops_cli/roadmap/runner_tools.py`.
- Documents: `docs/ROADMAP_WORKFLOW.md`.
- A repository with a `uv.lock` sees no change.

## Existing Tool Considered

`pre-commit` 4.7.0 of the devtools image, already in the runner image at `/usr/local/bin/pre-commit`. The change builds no tool and adds no version to the source.

## Dependencies

None.
