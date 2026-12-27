# Tasks

## 1. Resolve the repository root of each cited file

Kind: behavior. Reads: `src/devops_cli/ai/review/cited_code.py`, `src/devops_cli/core/repo.py`, `tests/ai/review/test_cited_code.py`. Changes: `src/devops_cli/ai/review/cited_code.py`, `tests/ai/review/test_cited_code.py`.

- [x] 1.1 Write the failing tests first in `tests/ai/review/test_cited_code.py`. Add a helper that makes a workspace folder with `.git` and `AGENTS.md`, a clone at `repos/owner/name` with `.git`, `pyproject.toml` and `runner.py` (`_RUNNER`). Test one saved workspace review with `ReviewPipelineOrchestrator(target_dir=workspace, ...)` and `FileReviewPayload(file_path="repos/owner/name/runner.py", findings=[_finding("repos/owner/name/runner.py:6")])`: after `generate_consolidated_report` and `session.publish()`, assert `findings.json` has `cited_code` `project == "name"` and `file == "runner.py"`. Add a second workspace with clones at `repos/owner/one` and `repos/owner/two`, one finding in each, and assert the saved findings record `("one", "one.py")` and `("two", "two.py")` (compare the sorted pairs). On the base the current code records `project == "workspace"` and a `repos/owner/...` file path for both cases.
  - Verification: `$ uv run pytest -n 4 tests/ai/review/test_cited_code.py` (fails before 1.2, passes after)
- [x] 1.2 Change `src/devops_cli/ai/review/cited_code.py`. Import `nearest_checkout` beside `main_checkout_of`. In `cited_code`, keep the `checkout` boundary check, then choose the file root as the nearest checkout of `resolved.parent` when it lies inside the reviewed checkout, otherwise the reviewed checkout root. Use that root for `project=main_checkout_of(file_root).name` and `file=resolved.relative_to(file_root).as_posix()`. Update the `cited_code` and `record_cited_code` docstrings to state the per-file repository root and that `checkout` bounds the cited files. Do not change `generate_consolidated_report` or the `record_cited_code` signature.
  - Verification: `$ uv run pytest -n 4 tests/ai/review/test_cited_code.py`
  - Verification: `$ uv run ruff check src/devops_cli/ai/review/cited_code.py tests/ai/review/test_cited_code.py`
  - Verification: `$ uv run mypy src/devops_cli/ai/review/cited_code.py`

## 2. Integration checks

Kind: other. Reads: `src/devops_cli/ai/review/cited_code.py`, `tests/ai/review/test_cited_code.py`. Changes: none.

- [x] 2.1 Run the cited-code tests and the other direct caller together with the source checks.
  - Verification: `$ uv run pytest -n 4 tests/ai/review/test_cited_code.py tests/review/test_review_syntax_masking.py`
  - Verification: `$ uv run ruff check src/devops_cli/ai/review/cited_code.py tests/ai/review/test_cited_code.py`
  - Verification: `$ uv run mypy src/devops_cli/ai/review/cited_code.py`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 11854-name-the-clone-in-cited-code` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/ai/review/test_cited_code.py tests/review/test_review_syntax_masking.py` and post the passed test counts in one comment on #11854.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
