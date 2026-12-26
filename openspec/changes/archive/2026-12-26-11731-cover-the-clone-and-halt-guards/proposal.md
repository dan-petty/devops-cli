# Proposal: Tests for the foreign clone, the masked credential and the halt of the sweep

## Why

#11565 and #11629 were merged before their last tests. Three guards had no test that fails when the guard is too wide or gone. One of them keeps the hooks of a foreign repository from running code on each commit. Another one keeps an unrelated error from stopping the whole installation.

## What Changes

- `tests/commands/test_devcontainer_clone_hooks.py`: an origin that names the own owner in another part gets no hooks. A clone whose project has no pre-commit uses the program on `PATH`.
- `tests/commands/test_devcontainer_doctor.py`: a masked value counts as a missing credential.
- `tests/commands/test_roadmap_sweep_guards.py`: an error that refuses no identity writes no halt, and the next repository still gets its work.

## Capabilities

No requirement changes: the change adds tests only.

## Impact

No code of `src/` changes.

## Existing Tool Considered

pytest with the fakes of the repository covers the need. The change adds no dependency.
