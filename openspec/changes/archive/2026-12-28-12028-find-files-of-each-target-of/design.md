# Design

## Context

See `proposal.md` - Why. Four facts shape the design.

- `_file_blocks` already labels a file from `label_root` when it has one, and else from the repository or target folder: `_collection_label` returns `_review_label(path, label_root, None)` when `label_root` is not `None` (`src/devops_cli/ai/review/runner.py:435-442`), and `_file_blocks` accepts the keyword `label_root` and passes it in (`:481-498`). `_prepare_path_content` already passes its `label_root` to `_file_blocks` (`:655-707`).
- `_prepare_watch_content` does not accept `label_root` and calls `_file_blocks(target, [file_path])` without one (`src/devops_cli/ai/review/runner.py:767-796`), so a watch page is named relative to the repository of its target. For two repositories each holding `same.py`, both pages are named `same.py`.
- `_resolve_multi_target_details` computes `label_root` with `_multi_target_label_root` only when `override_pages is None` (`src/devops_cli/commands/review.py:293-295`). `_multi_target_label_root` returns `None` when every target is in one repository, else the deepest directory that holds every target (`:237-248`). `_execute_path_review` passes `plan.label_root` and `plan.label_targets` to `execute_review_workflow` (`:349-370`), and `_resolve_file_path` resolves a label under the label root and inside one of the label targets when `label_root` is set (`src/devops_cli/ai/review/pipeline.py:2249-2254`, `:2271-2290`). With `label_root=None`, it tries `target_root / p`, `repo / p` and `target_root / p.name` (`:2255-2268`), so the second target's `same.py` label resolves to the first target's `same.py`.
- A plan-run probe of the current branch printed the watch label `same.py`, then `label_root=None`, `label_targets=()`, and the resolution `same.py -> one/same.py` for a change to `two/same.py`. The existing test `test_the_pages_of_a_watch_review_keep_their_labels_and_resolution` asserts that old result (`tests/ai/review/test_review_path_routing.py:790-803`).

## Goals / Non-Goals

**Goals:**

- A watch review of targets in more than one repository labels each changed file from the multi-target label root, and the review pipeline resolves each label to the file whose text the page holds.
- A watch review of one target, and of two folders of one repository, keeps its labels and resolution.
- Override pages from a watch change use the same label root and label targets as pages that a path review prepares itself.

**Non-Goals:**

- Change watch filtering, pattern matching, secret-scan routing, `_find_matching_watch_target`, `_multi_target_label_root`, `_resolve_file_path`, or `target_dir` behavior.
- Change branch, pull request or single-target path reviews.

## Decisions

### D1: Give `_prepare_watch_content` the optional keyword-only `label_root` of `_prepare_path_content`, and pass it to `_file_blocks`

`_prepare_watch_content` takes `label_root: Path | None = None` after `working_directory`, and each `_file_blocks(target, [file_path])` call passes `label_root=label_root` (`src/devops_cli/ai/review/runner.py:767-796`). The change is one optional keyword and one pass-through; the existing `_collection_label` decides the label exactly as it does for a non-watch path review (`:435-442`). With `label_root=None`, the function gives the labels it gives today. `_find_matching_watch_target` stays on the repository-relative label for inclusion and routing (`:745-764`), as `_partition_candidate_files` does for a non-watch review (`:445-456`).

### D2: The watch path computes the label root once with `_multi_target_label_root` and passes it to `_prepare_watch_content`

`_run_path_watcher` resolves its targets as `[(working_directory / t).resolve() for t in path_targets]` and computes `label_root = _multi_target_label_root(resolved_targets)` (`src/devops_cli/commands/review.py:237-248`), then passes `label_root=label_root` to `_prepare_watch_content` (`:390-396`). The same resolved paths feed `_prepare_watch_content` (`src/devops_cli/ai/review/runner.py:775`) and `_resolve_multi_target_details` (`src/devops_cli/commands/review.py:292`), so the labels and the plan agree on one root. For one target or for targets of one repository, `_multi_target_label_root` returns `None`, so a watch review there keeps its labels. The root is computed by the command layer as it already is for a non-watch path review (`:295`), not inside `runner.py`, which has no dependency on `_multi_target_label_root`.

### D3: `_resolve_multi_target_details` sets `label_root` and `label_targets` for override pages too

The conditional `if override_pages is None else None` and its comment are removed from `_resolve_multi_target_details` (`src/devops_cli/commands/review.py:293-295`). The method computes `label_root = _multi_target_label_root(resolved_targets)` for every call and returns `label_targets=tuple(resolved_targets) if label_root is not None else ()` as it already does (`:319-327`). `_execute_path_review` then passes both fields to `execute_review_workflow` (`:349-370`), and `_resolve_file_path` resolves each override page label under the root and inside one of the targets (`src/devops_cli/ai/review/pipeline.py:2249-2254`, `:2271-2290`). `_resolve_single_target_details` keeps `label_root=None` (`src/devops_cli/commands/review.py:281-283`), so a one-target watch review still resolves its repository-relative label.

### D4: The tests change the watch expectation and prove each target's resolution

`test_the_pages_of_a_watch_review_keep_their_labels_and_resolution` (`tests/ai/review/test_review_path_routing.py:790-803`) changes: it prepares the page for `two/same.py` with `label_root=folder.resolve()` and asserts `plan.label_root == folder.resolve()`, `plan.label_targets == (one.resolve(), two.resolve())`, and that `two/same.py` resolves to `(two / "same.py").resolve()` with the text of `_TWO_SAME`. New tests cover a changed file of the first target (`one/same.py` resolves to `(one / "same.py").resolve()`), a watch review of one target (label `same.py`, no label root), and a watch review of two folders of one repository (`pkg/one/same.py` and `pkg/two/same.py`, no label root). A command-level test stubs `DebouncedFileWatcher.watch` to send `[two / "same.py"]`, runs `devops review path one two --watch`, and asserts the workflow receives the page labelled `two/same.py`, `label_root=folder.resolve()` and `label_targets=(one.resolve(), two.resolve())`. The `git` fixture of the routing test file answers every git call with one repository (`tests/ai/review/test_review_path_routing.py` `_two_repositories`), so the two-repository tests reuse `_two_repositories` and the existing routing test setup.

## Rejected alternatives

- **Keep `label_root=None` for override pages and change only the watch page labels.** Without a label root, `_resolve_file_path` tries `[target_root / p, repo / p, target_root / p.name]` (`src/devops_cli/ai/review/pipeline.py:2255-2268`). A label that distinguishes the two targets, such as `two/same.py`, does not resolve through those candidates to `two/same.py`; and a label `same.py` cannot distinguish the two files at all. The existing label-root resolution (`:2249-2254`, `:2271-2290`) is the path that resolves a multi-target label, so the plan must carry the root and targets for override pages too.
- **Compute the label root inside `_prepare_watch_content` from `path_targets`.** This duplicates `_multi_target_label_root`, which needs `_git_repo_root` and currently lives in `src/devops_cli/commands/review.py:237-248`, and it can disagree with the label root of `_resolve_multi_target_details`. The non-watch path already computes the root once in the command layer and passes it to the page builder (`:295-307`); D2 follows that split.
- **Resolve watch page labels by target order in the pipeline.** The page label is the identity of a file in the review (`src/devops_cli/ai/review/runner.py:495-498`) and later stages read it, so a label that names `same.py` for two targets still collides. D1 labels the page from the label root instead.

## Risks / Trade-offs

- Labels of a multi-repository watch review change from `same.py` to `one/same.py` or `two/same.py`, and finding locations and session payloads follow the new label. A review of one target and a review of folders of one repository are unchanged because `_multi_target_label_root` returns `None` for them (`src/devops_cli/commands/review.py:244-246`).
- A watch change passes `override_pages` into `_resolve_multi_target_details`; after D3 that plan sets `label_root` for a multi-repository target list. The test at `tests/ai/review/test_review_path_routing.py:790-803` would fail if the old assertion stayed, so D4 replaces it in the same change.
- The label root can be above every target, and `_resolve_file_path` still requires the resolved path to stay inside one of `label_targets` (`src/devops_cli/ai/review/pipeline.py:2288-2289`), so a label cannot resolve to a file outside every target.

## Open Questions

None.
