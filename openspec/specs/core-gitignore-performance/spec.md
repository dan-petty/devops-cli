# core-gitignore-performance Specification

## Purpose

Evaluate repository `.gitignore` rules with `os.path` string slicing instead of per-parent `Path.relative_to` allocations while keeping all ignore verdicts identical.

## Requirements

### Requirement: String paths in the ignore evaluation
`GitignoreIndex.is_ignored` SHALL compute relative paths with `os.path` string operations and SHALL NOT call `Path.relative_to` per parent directory or per ignore file.

#### Scenario: A walk makes no Path.relative_to call
- **WHEN** `tests/core/test_gitignore_performance.py` walks a 500-folder fixture tree through `GitignoreIndex.is_ignored` and counts calls to `pathlib.Path.relative_to`
- **THEN** the `Path.relative_to` call count is `0` and every call returns the same boolean verdict as the reference rule evaluation

### Requirement: Ignore verdicts and folder walks stay identical
`GitignoreIndex.is_ignored` SHALL preserve every ignore verdict of `tests/core/test_gitignore_evaluation.py` and keep the same unignored file set across nested `.gitignore` trees while halving walk evaluation time.

#### Scenario: Nested repository walk keeps identical verdicts
- **WHEN** `tests/core/test_gitignore_evaluation.py` and `tests/core/test_gitignore_performance.py` run against `GitignoreIndex`
- **THEN** all verdict tests pass with identical results
