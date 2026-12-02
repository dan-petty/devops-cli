# Proposal: #7999

## Why
`_form_failure` in `src/devops_cli/roadmap/implement/implement_step.py` invoked `uv run pytest --collect-only -q -- <path>` without `--no-sync`. When a target repository checkout had no `uv.lock`, `uv run` performed a sync and wrote an untracked `uv.lock` into the working tree.

## What Changes
- Pass `--no-sync` in `_form_failure`'s `argv` (`[BIN_UV, "run", "--no-sync", BIN_PYTEST, "--collect-only", "-q", "--", form.path]`) without `--frozen`.
- Update `COLLECT` and add a checkout-without-`uv.lock` test in `tests/roadmap/implement/test_roadmap_implement_step_test_form.py`.

## Capabilities
### Modified Capabilities
- `roadmap-implement-step/inputs`: The test form collection command passes `--no-sync` (never `--frozen`) to `uv run`.

## Impact
- `src/devops_cli/roadmap/implement/implement_step.py` (`_form_failure`).
- `tests/roadmap/implement/test_roadmap_implement_step_test_form.py`.

## Feasibility
Confirmed at `src/devops_cli/roadmap/implement/implement_step.py:1667` and `tests/roadmap/implement/test_roadmap_implement_step_test_form.py:36`.

## Existing Tool Considered
No separate tool needed (alternatives verdict `none`): `uv run --no-sync` runs `pytest --collect-only -q` against the existing environment without syncing or writing `uv.lock`, and unlike `--frozen` does not require an existing `uv.lock`.
