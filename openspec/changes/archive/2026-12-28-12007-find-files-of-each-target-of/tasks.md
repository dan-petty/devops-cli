# Tasks

## 1. Name and resolve the file of each target of a path review

Kind: behavior. Reads: `src/devops_cli/commands/review.py`, `src/devops_cli/ai/review/runner.py`, `src/devops_cli/ai/review/pipeline.py`, `tests/ai/review/test_review_path_routing.py`. Changes: `tests/ai/review/test_review_path_routing.py`, `src/devops_cli/ai/review/runner.py`, `src/devops_cli/ai/review/pipeline.py`, `src/devops_cli/commands/review.py`.

- [x] 1.1 Write the failing tests first in `tests/ai/review/test_review_path_routing.py`, beside the existing `git` fixture and `_project` helper of that file, as design D4 gives them. Make the two git repositories `one` and `two` in a folder that is not a repository, each with `same.py` holding different text, and `only.py` in `two` alone. Register a git answer for each repository, matched on the `cwd` of the call, because the `git` fixture of the file matches every call with one repository. Add `test_a_multi_target_review_labels_each_target_s_file` (the pages of `one/same.py`, `two/only.py` and `two/same.py`, each label resolved through `ReviewPipelineOrchestrator(label_root=...)` to an existing path whose text the page holds), `test_a_file_that_only_the_second_target_holds_resolves`, `test_a_planning_document_of_a_later_target_stays_off_the_pages`, `test_a_single_target_keeps_its_label_and_resolution`, and `test_two_folders_of_one_repository_keep_their_repository_labels` (correction of dan-petty, 2026-12-28). On the base, the first three fail: two pages name `same.py`, `only.py` resolves to `one/only.py` and that path does not exist.
  - Verification: `$ uv run pytest -n 4 tests/ai/review/test_review_path_routing.py` (the new cases fail before 1.5 and pass after)
- [x] 1.2 In `src/devops_cli/ai/review/runner.py` give `_file_blocks` an optional keyword `label_root: Path | None = None`, and use `label_root` in place of `repo_root` and of `root` in `_review_label` for the page label when it is given; give `_prepare_path_content` the same optional keyword, pass it to `_file_blocks`, and label the routed files from it with `_review_label(p, label_root, None)`. Leave the file-target branch of `_prepare_path_content` labelled from `label_root` when it is given, and leave `_partition_candidate_files` and `_is_candidate_file_included` reading the repository-relative label (design D1). Change no existing caller, so a review with no label root keeps its labels.
  - Verification: `$ uv run ruff check src/devops_cli/ai/review/runner.py`
  - Verification: `$ uv run pytest -n 4 tests/ai/review/test_review_path.py tests/ai/review/test_review_runner.py`
- [x] 1.3 In `src/devops_cli/commands/review.py` add a frozen dataclass `_PathReviewPlan` with the fields `pages`, `title`, `routed_files`, `target_dir`, `target_ref` and `label_root`, and return it from `_resolve_single_target_details` (`label_root=None`) and from `_resolve_multi_target_details`. The multi-target resolver computes `label_root` with `_multi_target_label_root`: `None` when every target is in one repository, else the deepest common directory of the resolved targets with `os.path.commonpath`, replaced by its parent when that path is not a directory (design D1, correction of dan-petty, 2026-12-28). It passes `label_root=` to `_prepare_path_content` for each target. `_execute_path_review` reads the fields of the plan and passes `label_root=plan.label_root` to `execute_review_workflow` (design D3).
  - Verification: `$ uv run ruff check src/devops_cli/commands/review.py`
  - Verification: `$ uv run mypy src/devops_cli/commands/review.py`
- [x] 1.4 In `src/devops_cli/ai/review/runner.py` give `execute_review_workflow` and `_run_review_with_executor` an optional keyword `label_root: Path | None = None`, and pass it to the `ReviewPipelineOrchestrator` of `_run_review_with_executor` (design D2).
  - Verification: `$ uv run ruff check src/devops_cli/ai/review/runner.py`
- [x] 1.5 In `src/devops_cli/ai/review/pipeline.py` give `ReviewPipelineOrchestrator.__init__` an optional keyword `label_root: Path | None = None` and keep it in `self.label_root`. In `_resolve_file_path`, when `self.label_root` is set, resolve `label_root / fpath` for a relative `fpath`, keep the result only when it is inside `label_root` and exists, and fall back to `label_root / Path(fpath).name`; do not try the roots of `target_dir` or of its repository. When it is not set, leave the method as it is. Give `_pre_analysis_candidates` that same base for the relative path it records (design D2).
  - Verification: `$ uv run pytest -n 4 tests/ai/review/test_review_path_routing.py`

## 2. Integration checks

Kind: other. Reads: `src/devops_cli/commands/review.py`, `src/devops_cli/ai/review/runner.py`, `src/devops_cli/ai/review/pipeline.py`, `tests/ai/review/`, `tests/commands/`. Changes: none.

- [x] 2.1 Run the review tests around the path review, and the static checks of the three changed source files and the test file.
  - Verification: `$ uv run pytest -n 4 tests/ai/review/test_review_path_routing.py tests/ai/review/test_review_path.py tests/ai/review/test_review_runner.py tests/ai/review/test_review_pipeline.py tests/commands/test_review.py`
  - Verification: `$ uv run ruff check src/devops_cli/commands/review.py src/devops_cli/ai/review/runner.py src/devops_cli/ai/review/pipeline.py tests/ai/review/test_review_path_routing.py`
  - Verification: `$ uv run mypy src/devops_cli/commands/review.py src/devops_cli/ai/review/runner.py src/devops_cli/ai/review/pipeline.py`
- [x] 2.2 Run the hooks of the repository over the changed files.
  - Verification: `$ make lint`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 12007-find-files-of-each-target-of` after every task is ticked and the checks pass, so the delta writes the requirements into `openspec/specs/review-multi-target-paths/spec.md`.
- Pending an agent: after the pull request merges, run `uv run pytest -n 4 tests/ai/review/test_review_path_routing.py` and post in one comment on #12007 that the run reports the four multi-target path cases passing, and that `openspec/specs/review-multi-target-paths/spec.md` holds the requirement that each page resolves to the file of its own target.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
