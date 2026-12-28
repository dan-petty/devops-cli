# Design

## Context

See `proposal.md` - Why. Three facts shape the design.

- A page is a string that names its file on one line, `### File: <label>`, and every later stage finds the files of a review from those labels: `diff_file_names(page)` (`src/devops_cli/review/diff.py:101-104`), the deduplicated `all_files` of `execute_review_workflow` (`src/devops_cli/ai/review/runner.py:1559`), the per-file payloads of `init_per_file_payloads` (`src/devops_cli/ai/review/pipeline.py:2964-2979`), and the `findings.json` locations. A label is thus the identity of a file in one review, and two files of two targets cannot hold one label.
- `_resolve_file_path` is the one method that turns a label into a path. Every stage calls it through `self._resolve_file_path`, also as a callback (`src/devops_cli/ai/review/pipeline.py:2441`, `:2459`, `:2488`, `:2585`, `:2722`, `:3290`), so a change inside that method reaches the static scanners, the secret scan, the manifest admission, the ruff and mypy evidence and the coverage matrix.
- `_review_label` names a collected file relative to its own repository, else to the folder of the target (`src/devops_cli/ai/review/runner.py:428-432`). It is used both to label a page and to decide routing: `_partition_candidate_files` passes it to `is_secret_scan_only` (`src/devops_cli/ai/review/runner.py:444`), whose patterns match the whole path (`src/devops_cli/review/targets.py:42-44`; the probe in the proposal reads `True` for `openspec/changes/1-x/tasks.md` and `False` for `one/openspec/changes/1-x/tasks.md`).

## Goals / Non-Goals

**Goals:**

- Each page of a path review of more than one target resolves to the file whose text the page holds, and no label of one target resolves to a file of another target.
- Two targets that hold a file of the same name give two files of the review, with two labels and two payloads.
- A path review of one target keeps its labels and its resolution.
- A planning document, a generated reference or a lockfile of any target stays off the pages and reaches the secret scan as before.

**Non-Goals:**

- Change what `target_dir` feeds: the review config, the path classes, the `pyproject.toml` of the ruff and mypy evidence and the tree the scanners run in stay where they are (`src/devops_cli/ai/review/pipeline.py:2133`, `:2182`, `:2413`, `:3124`). A review of two repositories still reads the config of the first one.
- Change branch, pull request or single-target path labels, or `devops review path --watch`.
- Change the title `Multiple targets (<n> paths)` or the aggregation of one review (`src/devops_cli/commands/review.py:275`).

## Decisions

### D1: Label each file of a multi-target path review from the deepest directory that holds every target, when the targets are not all in one repository

`_resolve_multi_target_details` computes the label root once with `_multi_target_label_root`:

- when every target is in one repository, it is `None`, so the labels and the resolution of the review stay as they are today: `_review_label` names a file relative to the repository, and `_resolve_file_path` finds it from the root of that repository. The two folders `k8s/web` and `k8s/db` of one repository keep the labels `k8s/web/d.yaml` and `k8s/db/e.yaml`, and each one resolves to its own file (correction of dan-petty, 2026-12-28);
- otherwise (the targets are in different repositories, or a target is in no repository), it is the deepest common directory of the resolved targets, `Path(os.path.commonpath([...]))`, replaced by its parent when it is not a directory (two targets of one path). For `one` and `two` in one folder that is the folder.

`_prepare_path_content` takes an optional keyword `label_root: Path | None = None` and labels the page of each file and each routed file from that directory through `_collection_label`; `_file_blocks` takes the same optional keyword. The single-target resolver passes no label root, so its labels stay repository-relative.

The rule covers every shape of a multi-target review of several repositories: two repositories, a file target beside a folder target, and an absolute target. A label of such a review is then unique in the review and resolvable as `label_root / label`, which is what D2 uses. The alternative of prefixing only the colliding labels is rejected below.

Routed files get their label from the same root, so the secret scan resolves them too; which file is *routed* is still decided by the repository-relative label inside `_partition_candidate_files` (`src/devops_cli/ai/review/runner.py:435-446`), which stays unchanged.

### D2: The label root is the root that resolves a label when the review has one

`execute_review_workflow` and `_run_review_with_executor` take an optional `label_root: Path | None = None` and pass it to `ReviewPipelineOrchestrator(label_root=...)`, which keeps it in `self.label_root`. In `_resolve_file_path`:

- with no label root, the method does exactly what it does today (`src/devops_cli/ai/review/pipeline.py:2229-2248`);
- with a label root, the one root is that directory: the candidate is `label_root / fpath` for a relative `fpath`, and the resolved path must be inside `label_root` and inside one of the targets. A label that resolves inside a target to a missing file returns that resolved path, so scanners find the file missing in its own target. Any other label falls back to `label_root / ".unresolved" / name`, a path below the label root that no file has. The roots of `target_dir` and of its repository are not tried, so no fallback can reach a file of another target, which is the reported fault (`one/only.py`, correction of dan-petty, 2026-12-28).

`_pre_analysis_candidates` records a path relative to the same root (`src/devops_cli/ai/review/pipeline.py:2280-2287`), so the metadata keys of a multi-target review are `one/same.py` and `two/same.py` instead of an absolute path outside the first repository.

The callback signature `resolve_file_path(label) -> Path` is unchanged, so the scanners, the admission of findings, the manifest reading, the evidence tools and the coverage matrix need no edit.

### D3: The two resolvers of `commands/review.py` return one frozen dataclass

They return a six-field positional tuple today (`src/devops_cli/commands/review.py:224`, `:257`). Six positional fields are easy to swap, so both return one frozen dataclass `_PathReviewPlan(pages, title, routed_files, target_dir, target_ref, label_root)` beside them, the single-target one with `label_root=None`. `_execute_path_review` reads the fields and passes `label_root=plan.label_root` to `execute_review_workflow`. `grep -rn "_resolve_multi_target_details\|_resolve_single_target_details" src/ tests/` finds no other caller.

### D4: The tests of the issue use the two targets of the issue and read the text of each page

`tests/ai/review/test_review_path_routing.py` gets the five cases of the spec delta:

1. `one` and `two` are two git repositories in one folder, both holding `same.py` with different text. `_resolve_multi_target_details([Path("one"), Path("two")], "*.py", folder, None)` gives three pages with the labels `one/same.py`, `two/only.py` and `two/same.py`; a `ReviewPipelineOrchestrator` built with `label_root=plan.label_root` and a `MagicMock` client resolves each page's label to a path that exists, and the text of each page holds the text of the file it resolved to. That last check is the point of the issue: the text the model reads and the path the checks read are one file.
2. The same review resolves the page of `only.py`, which only `two` holds, to `two/only.py`, and the path exists.
3. With the pattern `*`, `two` alone holding `openspec/changes/1-x/tasks.md` still routes that file off the pages, its label is `two/openspec/changes/1-x/tasks.md`, and that label resolves to the file (D1).
4. A single target `one` gives the label `same.py`, sets no label root, and resolves it to `one/same.py`, as today.
5. The two folders `pkg/one` and `pkg/two` of one repository set no label root; their labels are `pkg/one/same.py` and `pkg/two/same.py`, relative to the repository, and each label resolves to its own file (correction of dan-petty, 2026-12-28).

The `git` fixture of that file answers every git call with the transcript of the first repository (`lambda _: True`, `tests/ai/review/test_review_path_routing.py:198`), and a page builder of two repositories starts git in each of them (`_git_repo_root` and the `ls-files` listing of `_list_git_tracked_candidates`). The test therefore registers one answer for each repository, matched on `call.cwd` (`ProcessCall.cwd`, `tests/support/fakes/process.py:38`), or registers its repositories through one `git` helper that answers per root.

## Rejected alternatives

- **Resolve each label by its name in a table of `label -> target folder`.** The measurement of the proposal shows the labels of `one/same.py` and `two/same.py` are both `same.py`, so a table keyed by the label holds one entry for two files. `execute_review_workflow` also deduplicates the labels into one `all_files` entry and one payload (`src/devops_cli/ai/review/runner.py:1559`, `src/devops_cli/ai/review/pipeline.py:2964-2966`), so the two files would still share one payload of both texts under one path. The label must change first (D1).
- **Set `target_dir` to the directory that holds every target and resolve labels from there.** `find_repo_root(target_dir)` gives the review config and the path classes (`src/devops_cli/ai/review/pipeline.py:2133`, `:2182`), the `pyproject.toml` of the ruff and mypy evidence (`:3124`) and the tree the scanners and the canaries run in (`:2208`, `:2413`). For two repositories in a folder that is no repository, every one of those lookups would leave the reviewed repository.
- **Run one review workflow for each target folder.** The report, the deduplication and the title are those of one session (`src/devops_cli/ai/review/runner.py:1647-1695`), so `N` workflows write `N` sessions and `N` payload sets for one command, and a finding that needs both targets stays apart. That is the alternative the refinement of #12007 already rejected.
- **Prefix only the labels that collide.** The rule then depends on the whole target list, so the label of a file changes when a second target is added, and a test can only cover the collisions it guesses. D1 gives one rule with one proof.

## Risks / Trade-offs

- Labels of a path review of several repositories change from `same.py` to `one/same.py`. Findings and session payloads of such reviews name the file from the target folder. A review of one target, and a review of folders of one repository, are untouched, and pre-1.0 there is no compatibility surface.
- The routing predicate reads the repository-relative label while a page carries the label-root-relative one. A future edit that passes a page label to `is_secret_scan_only` would let a planning document onto the pages of a multi-target review; case 3 of D4 fails then.
- A label root that is far above the targets (two targets in different trees, which share `/`) gives long labels. They stay unique and resolvable, and no file outside the targets is read, because a label comes from a file that the page builder collected.

## Open Questions

- `devops review path --watch` with more than one target labels each page from its own target (`src/devops_cli/ai/review/runner.py:770-771`) while the workflow resolves against one `target_dir`, which is the same class of fault. It is out of scope here because the issue names the non-watch path review; it wants its own issue.
