# Design

## Decisions

- Precompute `self._root_str = os.fspath(self.repo_root)` and `self._root_prefix` in `GitignoreIndex.__post_init__`, plus precomputed string paths for `.git/info/exclude` and root `.gitignore`.
- Cache compiled specs by string ignore-file path using `os.stat` instead of constructing `Path` keys on every parent lookup.
- Normalize input `target` once with `os.path.join` + `os.path.normpath`, verify root containment with string equality/prefix matching, and slice the relative POSIX path string along `'/'` separators for each parent directory and offset-sliced ignore-file base.
- Keep `GitignoreIndex.is_ignored` and `is_ignored_by_git` signatures unchanged and preserve all contract tests in `tests/core/test_gitignore_evaluation.py`.
- Verify zero `Path.relative_to` calls and verdict parity in `tests/core/test_gitignore_performance.py`, plus measure the 3,000-folder speedup (>2x faster) in one process against a reference copy of the `Path.relative_to` loop (`ast-grep` rule `test-elapsed-upper-bound` prohibits wall-clock elapsed upper bounds inside `tests/**`).

## Rejected alternatives

- Switching to `PurePosixPath.relative_to`: still allocates `Path`/`PurePosixPath` instances and scans `parents` on every call.
- Caching per-parent ignore verdicts: requires invalidation hooks across dynamic edits when string slicing already eliminates the allocation overhead.
- Adding a parent-verdict flag to `is_ignored`: alters public call sites across `repo.py`, `indexer.py`, `repomap.py`, and `file_watcher.py`.
