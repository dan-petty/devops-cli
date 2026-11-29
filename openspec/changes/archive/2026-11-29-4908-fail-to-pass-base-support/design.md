# Design

## Decisions

1. **Support-file predicate**: `is_support_file(path)` returns true when `path` is under `tests/` and neither `is_test_file(path)` (`tests/**/test_*.py`) nor `is_gate_check(path)` (direct `.py` module under `tests/gate/<row>_checks/`, excluding `__init__.py`). This naturally includes `tests/conftest.py`, `tests/support/**`, fixtures, and `tests/gate/<row>_checks/__init__.py`.
2. **Restore after head `tests/` overlay**: `materialise_base_with_head_tests` continues to create the `merge_base` detached worktree (so deleted files on `head` remain present from base) and overlays `head`'s `tests/` directory, then restores each `rel_path` in `support_files` with `read_file_at_revision(root, merge_base, rel_path)` when non-None (keeping `head` versions for newly added support files absent from `merge_base`).
3. **Dry-run parity**: `plan_fail_to_pass` emits the `ls-tree` and conditional `cat-file` steps inside the base replay section with condition `both(replay, "a changed support file exists")`, matching runtime `run_fail_to_pass` calls step-for-step with zero extra git subprocesses when no support file changed.
4. **Collection error proof preserved**: Keeps `#6372`/`#6400` behavior (`TestCaseOutcome.proves_fix` counts collection/setup errors on base as proofs) and directs authors in `CONTRIBUTING.md` to put new helpers imported by changed tests in a new support file or in the changed test file.

## Rejected alternatives

- **Replaying only `tests/support/`**: Misses `tests/conftest.py` fixes (`#3990`, `#4711`).
- **Refusing collection errors on base**: Contradicts `#6372`/`#6400` (`ci-fail-to-pass` spec).
- **Adding another `git archive <merge_base>` call unconditionally**: Adds extra subprocess overhead on every run even when no support file changed, breaking plan parity.
