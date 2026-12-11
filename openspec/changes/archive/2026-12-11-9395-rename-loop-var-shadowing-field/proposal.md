# Proposal: #9395

## Why

Issue #9395 fixes a Ruff v0.17.7 `F402` (`import-shadowed-by-loop-var`) lint error in `src/devops_cli/config/settings.py`. The loop variable `field` in `DataConfig._rebase_child_paths_if_custom_dir` shadows `from dataclasses import dataclass, field` from line 17. This error blocks the `Static Analysis` check when updating `ruff` to v0.17.7.

## What Changes

Rename the loop variable `field` to `field_name` in `DataConfig._rebase_child_paths_if_custom_dir` (`src/devops_cli/config/settings.py`). This refactor alters no behavior that a consumer observes, so it has no spec delta and sets `skip_specs: true` in `.openspec.yaml`. The change fits one pull request.

## Capabilities

None. This change is a local variable rename with no observable behavior change.

## Impact

`DataConfig._rebase_child_paths_if_custom_dir` behaves identically while passing Ruff v0.17.7 `F402` checks.

## Feasibility

Confirmed by running `uvx --from ruff==0.17.7 ruff check --config pyproject.toml` on the repository tree, which reported one error: `import-shadowed-by-loop-var: Import \`field\` from line 17 shadowed by loop variable` at `src/devops_cli/config/settings.py:2752:17`. Verified with `git grep -n '\bfield\b' src/devops_cli/config/settings.py` that `field` is used at `src/devops_cli/config/settings.py:3323`.

## Existing Tool Considered

Ruff v0.17.7 already detects and enforces `F402`. This change fixes the source line to satisfy Ruff and adds no internal tool or code. No internal code is deleted.
