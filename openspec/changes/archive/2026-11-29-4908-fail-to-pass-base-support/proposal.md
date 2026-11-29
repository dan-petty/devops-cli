# Proposal: #4908

## Why

When a fix modifies shared test support code (`tests/support/`, `tests/conftest.py`, or any non-test, non-gate-check file under `tests/`), `devops ci fail-to-pass` currently overlays the entire `tests/` directory of `head` onto the merge base. That puts the fixed support code onto the base tree, letting changed tests pass on base when they should fail.

## What Changes

- Classify changed files under `tests/` that are neither `tests/**/test_*.py` modules nor `tests/gate/<row>_checks/*.py` check modules (`__init__.py` excluded) as support files (`ChangedTests.support_files`).
- In `materialise_base_with_head_tests` (`src/devops_cli/ci/fail_to_pass.py`), restore each changed support file to its merge-base version via `read_file_at_revision` when the merge base holds it, keeping head versions for new support files and preserving base files deleted on head.
- Update `plan_fail_to_pass` so `--dry-run` lists the `ls-tree` and `cat-file` reads for changed support files without running processes.
- Keep the existing `#6372`/`#6400` proof rule that a changed test which errors on base at collection or setup (for example importing a head-only helper from a replayed base support module) counts as `errored on base` and satisfies the replay, and keep the `#6210` scope rule (`needs_proof=False` when neither `src/` `.py` code nor `tests/gate/` changed).
- Update `CONTRIBUTING.md` (`Fail-to-Pass Evidence`) with the base support-file replay rule.

## Capabilities

### Modified Capabilities

- `ci-fail-to-pass`: Restore merge-base versions of changed support files during base materialization and list their git reads in `--dry-run`.

## Impact

- `src/devops_cli/ci/fail_to_pass.py`
- `tests/ci/test_fail_to_pass.py`
- `CONTRIBUTING.md`

## Feasibility

Verified directly in `src/devops_cli/ci/fail_to_pass.py`: `materialise_base_with_head_tests` overlays `head`'s `tests/` on top of the detached `merge_base` worktree, and `read_file_at_revision` already exists in `src/devops_cli/git/operations.py` to read base file contents via `ls-tree` + `cat-file`.

## Existing Tool Considered

No open external tool classifies `tests/` files into test, gate-check, and support modules or overlays mixed base/head file versions cleanly on this project's `fail-to-pass` harness. Extending `fail_to_pass.py` reuses `read_file_at_revision` (~60 lines plus tests; ~2,000 tokens to build, ~500 tokens per future fix).
