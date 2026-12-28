# Proposal

## Why

`devops review path` takes more than one target, and with two folders it looks for the files of the second folder in the first one (#12007). `_resolve_multi_target_details` returns one `target_dir`, the first target that is a folder (`src/devops_cli/commands/review.py:261-272`), and every page is then resolved against it by `_resolve_file_path` (`src/devops_cli/ai/review/pipeline.py:2229-2248`). A file of the second folder that the first folder lacks resolves to a path that does not exist, so no scanner reads a file. A file of the second folder whose name the first folder also has resolves to the other file, so the model reads the text of one file and the checks read another.

The two folders also give their files the same label today: `_review_label` names a file relative to its own repository (`src/devops_cli/ai/review/runner.py:428-432`), so `one/same.py` and `two/same.py` are both `same.py` on their page, and the review keeps one file entry for both (`src/devops_cli/ai/review/runner.py:1559`).

## What Changes

- A path review of more than one target that is not in one repository labels each file relative to the deepest directory that holds every target, so `one/same.py` and `two/same.py` are two files of the review, with two labels, two pages and two payloads. A path review of one target, and a path review of folders of one repository, keep their labels, relative to the repository of the target (correction of dan-petty, 2026-12-28).
- The label root travels with the review: `_prepare_path_content` and `_file_blocks` take an optional `label_root` (`src/devops_cli/ai/review/runner.py`), `execute_review_workflow` and `ReviewPipelineOrchestrator` take an optional `label_root`, and `_resolve_file_path` resolves a label against that root, without the fallbacks that resolve a name inside the one `target_dir`.
- The routing predicate stays on the repository-relative label: a planning document, a generated reference or a lockfile of any target still stays off the pages and still reaches the secret scan.
- `_resolve_single_target_details` and `_resolve_multi_target_details` in `src/devops_cli/commands/review.py` return one frozen dataclass `_PathReviewPlan` with the pages, title, routed files, `target_dir`, `target_ref` and `label_root`.
- Add offline tests in `tests/ai/review/test_review_path_routing.py`: two folders that both hold `same.py`, a file that only the second folder holds, a planning document in the second folder, a single-target review, and two folders of one repository.
- The change alters what a consumer observes: the file labels of a multi-target path review appear in the page text, in the finding locations and in the session payload, and the files that the scanners and the checks read change. It therefore carries a spec delta.
- Fits one pull request.

## Capabilities

### New Capabilities

- `review-multi-target-paths`: how a path review of more than one target labels the file of each page, resolves that label to a file, and keeps the secret-scan routing of each target.

### Modified Capabilities

None.

## Impact

- Changed source: `src/devops_cli/commands/review.py`, `src/devops_cli/ai/review/runner.py`, `src/devops_cli/ai/review/pipeline.py`.
- Tests: `tests/ai/review/test_review_path_routing.py`, with `tests/ai/review/test_review_path.py`, `tests/ai/review/test_review_runner.py` and `tests/commands/test_review_*.py` as regression cover.
- Spec delta: `openspec/changes/12007-find-files-of-each-target-of/specs/review-multi-target-paths/spec.md`; the archive creates `openspec/specs/review-multi-target-paths/spec.md`.
- No command, option, message, setting, manifest or dependency changes, so no document is regenerated.
- `target_dir` keeps its other meanings: the review config, the path classes, the `pyproject.toml` of the ruff and mypy evidence and the tree the scanners run in still come from it (`src/devops_cli/ai/review/pipeline.py:2133`, `:2182`, `:2413`, `:3124`).

## Feasibility

**Premise verdict:** holds

- A plan-run probe of the branch (base `main` at 4a2cd630b) through `uv run python` made the two git repositories `one` and `two` of the issue, each with `same.py`, and `only.py` in `two` alone, and called `_resolve_multi_target_details([Path("one"), Path("two")], "*.py", folder, None)`. It printed `target_dir /tmp/tmpp0x610bn/one`, the labels `same.py`, `only.py`, `same.py`, then `same.py -> one/same.py exists True` and `only.py -> one/only.py exists False`. This is the measurement of the issue.
- `_resolve_file_path` takes its roots from the one `target_dir` (`src/devops_cli/ai/review/pipeline.py:2235-2248`), and `_resolve_multi_target_details` sets that one directory to the first target that is a folder (`src/devops_cli/commands/review.py:261-272`).
- A plan-run probe through `uv run python` printed `is_secret_scan_only('openspec/changes/1-x/tasks.md')` as `True`, and the same label under a closed target folder, `'one/openspec/changes/1-x/tasks.md'`, as `False`. The routing predicate matches the whole repository-relative path (`src/devops_cli/review/targets.py:42-44`), so the label of a page must not feed it.
- `grep -rn "_resolve_multi_target_details" src/ tests/` finds one caller, `_execute_path_review` (`src/devops_cli/commands/review.py:302`), and no test.

## Existing Tool Considered

The alternatives check of 2026-12-28 in the #12007 body records `none`: its two searches (`python path resolution relative file to base directory pathlib`, `library to resolve relative file names against a target directory multi-target`) found only the standard relative-reference resolution of `pathlib` and of the WHATWG URL API, and no library that binds each page of one review to its own target folder. The second finding is the need itself: a library can resolve a name against a base directory, and `pathlib` does that here; what is missing is the per-page base directory, which only this review pipeline knows. The change builds that binding in `pathlib` and one optional keyword parameter. Cost: about 3,000 tokens to write the code and its tests, about 1,500 tokens to keep and fix it, and under one hour of elapsed time. Internal code deleted: none. The basename fallback `target_root / p.name` of `_resolve_file_path` (`src/devops_cli/ai/review/pipeline.py:2238`, `:2248`) stays for the reviews that have no label root and is not used for a path review of more than one target.
