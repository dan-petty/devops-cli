# Name both accepted branch forms in the guide and the docstrings

## Why

Closes #5428. The `branch-name` pre-commit hook accepts two forms, `<type>/<issue>-<slug>` and `ci/repository-template` (`.pre-commit-config.yaml`, `openspec/specs/branch-name-hook/spec.md`). Three texts state the rule wrongly. `CONTRIBUTING.md` says that the hook refuses a commit on a branch that "breaks either form", which says that it refuses every branch, because each name breaks at least one form. The module docstrings of `src/devops_cli/git/branch_form.py` and `tests/git/test_branch_form.py` say that the hook refuses a branch that breaks `<type>/<issue>-<slug>`, and `ci/repository-template` breaks that form.

## What Changes

- `CONTRIBUTING.md` says that the hook refuses a commit on a branch that fits neither accepted form.
- The two module docstrings say that the hook accepts `ci/repository-template` beside the main form.

No code, no hook and no test changes.

## Capabilities

None. The change edits text, so it carries no spec delta (`skip_specs`).

## Impact

A reader of the guide and of the two docstrings gets the rule that the hook enforces.

## Feasibility

`openspec/specs/branch-name-hook/spec.md` and the `branch-name` hook in `.pre-commit-config.yaml` state the two forms. The test `tests/git/test_branch_form.py` already proves the behavior of the pattern.

## Existing Tool Considered

None is necessary: the change edits text only. A test of the hook name would hold a value of a real config file, which the owner removed on 2026-11-25 (#7234).
