# Proposal: #8052

## Why

`tests/invariants/test_workflow_contracts.py` asserts two versions of `.pre-commit-config.yaml`: `minimum_pre_commit_version` and the `rev` of `pre-commit/pre-commit-hooks` (#8052). An update of either value fails the test, although no code changes. The living spec `ci-gate-rows` requires the same two values.

## What Changes

- Delete the test `test_pre_commit_hooks_keep_local_no_sync_pins_and_expanded_pre_push`. Each of its assertions is a value of `.pre-commit-config.yaml`.
- The requirement of the local Ruff hooks names no version, and its name changes with it.
- The two scenarios that named the deleted test name pre-commit as their proof.

`.pre-commit-config.yaml` does not change.

## Capabilities

### Modified Capabilities

- `ci-gate-rows`: The requirement of the local hooks names no version.

## Impact

- A Renovate update of a hook revision needs no edit under `tests/`.
- No test asserts the order of the `pre-push` hooks. `test_the_pre_push_hooks_end_before_the_agent_shell_limit` still bounds their total time.

This change fits one pull request.

## Feasibility

The base holds both assertions. docs/TESTING.md, "Which change gets a test", allows no test that asserts a value of a config file. `uv run pre-commit validate-config` passes on the unchanged file.

## Existing Tool Considered

pre-commit refuses to run when its version is below `minimum_pre_commit_version`, and `pre-commit validate-config` checks the form of the file. Renovate's pre-commit manager moves each `rev`. The change deletes our copy of these checks and builds nothing.
