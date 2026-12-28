# Tasks

## 1. Label and resolve watch pages of each target

Kind: behavior. Reads: `src/devops_cli/ai/review/runner.py`, `src/devops_cli/commands/review.py`, `src/devops_cli/ai/review/pipeline.py`, `tests/ai/review/test_review_path_routing.py`. Changes: `tests/ai/review/test_review_path_routing.py`, `src/devops_cli/ai/review/runner.py`, `src/devops_cli/commands/review.py`.

- [x] 1.1 Write the failing tests first in `tests/ai/review/test_review_path_routing.py`, beside the existing `_two_repositories` helper and `_resolved_pages` helper. Change `test_the_pages_of_a_watch_review_keep_their_labels_and_resolution` to prepare `two/same.py` with `label_root=folder.resolve()`, give those pages as `override_pages` to `_resolve_multi_target_details`, and assert `plan.label_root == folder.resolve()`, `plan.label_targets == (one.resolve(), two.resolve())`, and `resolved == {"two/same.py": (two / "same.py").resolve()}` with `_TWO_SAME` in the page text. Add tests for a changed file `one/same.py` resolving to `(one / "same.py").resolve()` with `_ONE_SAME` in the page text, for a watch review of one target keeping `same.py`, and for a watch review of two folders `pkg/one` and `pkg/two` of one repository keeping `pkg/one/same.py` and `pkg/two/same.py` with no label root. Add a command-level test that stubs `DebouncedFileWatcher.watch` to call `self.on_change([two / "same.py"])`, runs `devops review path one two --watch` from `folder`, and asserts the workflow receives the page labelled `two/same.py` with `label_root=folder.resolve()` and `label_targets=(one.resolve(), two.resolve())`. On the base, the first test fails on the old label and `label_root=None`.
  - Verification: `$ uv run pytest -n 4 tests/ai/review/test_review_path_routing.py` (the new assertions fail before 1.4 and pass after)
- [x] 1.2 In `src/devops_cli/ai/review/runner.py` give `_prepare_watch_content` the optional keyword-only parameter `label_root: Path | None = None` after `working_directory`, and pass `label_root=label_root` to each `_file_blocks(target, [file_path])` call. Leave `_find_matching_watch_target`, `_is_watch_candidate_included` and the case `label_root=None` as they are (design D1).
  - Verification: `$ uv run ruff check src/devops_cli/ai/review/runner.py`
  - Verification: `$ uv run mypy src/devops_cli/ai/review/runner.py`
- [x] 1.3 In `src/devops_cli/commands/review.py` remove the `if override_pages is None else None` condition and its stale comment from `_resolve_multi_target_details`, so it computes `label_root = _multi_target_label_root(resolved_targets)` and returns `label_targets=tuple(resolved_targets) if label_root is not None else ()` also when `override_pages` is not `None` (design D3).
  - Verification: `$ uv run ruff check src/devops_cli/commands/review.py`
  - Verification: `$ uv run mypy src/devops_cli/commands/review.py`
- [x] 1.4 In `src/devops_cli/commands/review.py` compute the resolved targets and `label_root = _multi_target_label_root(resolved_targets)` in `_run_path_watcher`, and pass `label_root=label_root` to `_prepare_watch_content` (design D2).
  - Verification: `$ uv run pytest -n 4 tests/ai/review/test_review_path_routing.py`

## 2. Integration checks

Kind: other. Reads: `src/devops_cli/ai/review/runner.py`, `src/devops_cli/commands/review.py`, `tests/ai/review/`, `tests/commands/`. Changes: none.

- [x] 2.1 Run the review path tests and the static checks of the two changed source files and the test file.
  - Verification: `$ uv run pytest -n 4 tests/ai/review/test_review_path_routing.py tests/ai/review/test_review_path.py tests/ai/review/test_review_runner.py tests/ai/review/test_review.py`
  - Verification: `$ uv run ruff check src/devops_cli/commands/review.py src/devops_cli/ai/review/runner.py tests/ai/review/test_review_path_routing.py`
  - Verification: `$ uv run mypy src/devops_cli/commands/review.py src/devops_cli/ai/review/runner.py`
- [x] 2.2 Run the hooks of the repository over the changed files.
  - Verification: `$ make lint`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12028-find-files-of-each-target-of` after every task is ticked and the checks pass, so the delta writes the modified requirements into `openspec/specs/review-multi-target-paths/spec.md`.
- Pending an agent: after the pull request merges, run `uv run pytest -n 4 tests/ai/review/test_review_path_routing.py` and post in one comment on #12028 that the watch review tests pass, that a watch change of `two/same.py` resolves to `two/same.py`, and that `openspec/specs/review-multi-target-paths/spec.md` holds the watch multi-target requirement.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
