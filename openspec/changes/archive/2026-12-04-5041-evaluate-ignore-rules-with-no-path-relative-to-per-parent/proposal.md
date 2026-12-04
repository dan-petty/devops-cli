# Proposal: #5041

## Why

`GitignoreIndex.is_ignored` (`src/devops_cli/core/gitignore.py`) calls `Path.relative_to` inside `_relative` and again inside `_match` for every parent folder and every in-scope ignore file. In Python 3.14, `Path.relative_to` walks `Path.parents` and allocates new `Path` objects per call, making repository walks spend most of their CPU time in `pathlib`.

## What Changes

- Compute repository-relative POSIX path strings once in `GitignoreIndex` with `os.path` string operations instead of `Path.relative_to`.
- Store string path prefixes for in-scope ignore specs so parent and leaf checks slice strings without constructing intermediate `Path` objects or calling `Path.relative_to`.
- Add `tests/core/test_gitignore_performance.py` verifying zero `Path.relative_to` calls per walk and full parity with existing ignore verdicts.

## Capabilities

### New Capabilities

- `core-gitignore-performance`: String-based relative path slicing in `GitignoreIndex.is_ignored` eliminating per-parent `Path.relative_to` allocations while preserving all ignore verdicts.

## Impact

- `src/devops_cli/core/gitignore.py`
- `tests/core/test_gitignore_performance.py`

## Feasibility

Verified directly in `src/devops_cli/core/gitignore.py`: `_relative` calls `collapsed.relative_to(self.repo_root)`, `is_ignored` builds `current / part`, and `_match` calls `target.relative_to(base)` on each `(spec, base)` in `scope`.

## Existing Tool Considered

`pathspec` continues to evaluate git wildmatch rules in memory, and standard-library `os.path` replaces `Path.relative_to` string slicing (`git check-ignore --stdin` spawns a subprocess at ~39.5 ms per file).
