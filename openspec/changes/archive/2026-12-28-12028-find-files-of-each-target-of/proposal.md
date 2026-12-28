# Proposal

## Why

`devops review path --watch` with targets in more than one repository can scan the wrong file, or no file, for a changed file of the second target (#12028). `_prepare_watch_content` labels each page from the repository of its own target and has no label root (`src/devops_cli/ai/review/runner.py:767-796`), and `_resolve_multi_target_details` sets `label_root` to `None` when it receives prepared watch pages (`src/devops_cli/commands/review.py:293-295`). The review then resolves the label `same.py` against the folder of the first target alone (`src/devops_cli/ai/review/pipeline.py:2255-2268`). Issue #12007 (closed as completed) corrected the same fault for a path review without `--watch` in commit `7fba2e1ed`, and left watch mode out.

## What Changes

- `_prepare_watch_content` in `src/devops_cli/ai/review/runner.py` takes an optional keyword-only `label_root: Path | None = None` and passes it to `_file_blocks`, so a watch page of a review with several repositories is labelled relative to the deepest directory that holds every target, as a non-watch path review labels its pages. With `label_root=None`, a one-target watch review and a watch review of two folders of one repository keep their labels.
- `_run_path_watcher` in `src/devops_cli/commands/review.py` passes `_multi_target_label_root` of its resolved targets as `label_root` to `_prepare_watch_content`.
- `_resolve_multi_target_details` sets `label_root` from `_multi_target_label_root` of its resolved targets and sets `label_targets` to those targets also when `override_pages` is not `None`. A watch review therefore resolves each prepared page label against the label root and inside one of the targets, and removes the old watch exception.
- Update `test_the_pages_of_a_watch_review_keep_their_labels_and_resolution` in `tests/ai/review/test_review_path_routing.py`, which asserts the old labels and `label_root=None`, and add tests for a changed file of the second target, a changed file of the first target, a watch review of one target, a watch review of two folders of one repository, and the watch command's change stream.
- The labels and resolved paths of a multi-repository watch review are observable in page text, finding locations and session payloads, so this change carries a spec delta. It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `review-multi-target-paths`: watch pages of a multi-target path review are labelled from the multi-target label root, override pages from a watch change carry that label root and its target list to the review pipeline, and a watch review of one target or of two folders of one repository keeps its labels.

## Impact

- Changed source: `src/devops_cli/ai/review/runner.py`, `src/devops_cli/commands/review.py`.
- Tests: `tests/ai/review/test_review_path_routing.py`, with `tests/ai/review/test_review.py` and the other review path tests as regression cover.
- Spec delta: `openspec/changes/12028-find-files-of-each-target-of/specs/review-multi-target-paths/spec.md`.
- No command, option, message, setting, manifest or dependency changes, so no document is regenerated.

## Feasibility

**Premise verdict:** holds

- A plan-run probe of the branch at `5c7c343af` through `uv run python` made git repositories `one` and `two` in one folder, each with a different `same.py`, and called `_prepare_watch_content([two / "same.py"], [one, two], "*.py", working_directory=folder)`. It printed the label `same.py`, then `_resolve_multi_target_details` printed `label_root=None` and `label_targets=()`, and the review pipeline resolved `same.py` to `one/same.py`.
- `_prepare_watch_content` has no `label_root` parameter and calls `_file_blocks(target, [file_path])` without one (`src/devops_cli/ai/review/runner.py:767-796`), while `_file_blocks` and `_collection_label` already accept a label root (`src/devops_cli/ai/review/runner.py:435-442`, `:481-498`). `_prepare_path_content` already passes one (`src/devops_cli/ai/review/runner.py:655-707`).
- `_resolve_multi_target_details` sets `label_root = _multi_target_label_root(resolved_targets) if override_pages is None else None` (`src/devops_cli/commands/review.py:293-295`) and `_run_path_watcher` calls `_prepare_watch_content` without a label root (`src/devops_cli/commands/review.py:390-396`).
- `uv run pytest -n 4 tests/ai/review/test_review_path_routing.py -q` passed 21 tests on this branch. The test `test_the_pages_of_a_watch_review_keep_their_labels_and_resolution` (`tests/ai/review/test_review_path_routing.py:790-803`) asserts the old `(plan.label_root, plan.label_targets) == (None, ())` and the resolution `{"same.py": one / "same.py"}`.

## Existing Tool Considered

The alternatives check of 2026-12-28 in the #12028 body records verdict `none`: no maintained tool or library resolves watch labels against each target root, and the fault is in the project's own watch and label code. The change builds instead by extending the existing label-root option of `_file_blocks` and `_prepare_path_content` (`src/devops_cli/ai/review/runner.py:435-498`, `:655-707`) and reusing `_multi_target_label_root` (`src/devops_cli/commands/review.py:237-248`) and the existing pipeline resolution under a label root (`src/devops_cli/ai/review/pipeline.py:2238-2290`). Written cost: about 15,000 tokens and under one hour of elapsed time. Internal code deleted: none; the watch exception in `_resolve_multi_target_details` is removed and no function is deleted.
