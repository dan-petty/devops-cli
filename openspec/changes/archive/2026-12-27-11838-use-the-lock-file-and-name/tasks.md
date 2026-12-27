# Tasks

## 1. Add the public main checkout helper

Kind: behavior. Reads: `src/devops_cli/core/repo.py`, `tests/core/test_data_dir_worktrees.py`. Changes: `src/devops_cli/core/repo.py`, `tests/core/test_data_dir_worktrees.py`.

- [x] 1.1 Write the failing test first in `tests/core/test_data_dir_worktrees.py`. Use the `nested_worktree` fixture for the workspace `main` with `.git` and `pyproject.toml`, make a clone at `main / "repos" / "org" / "clone"` with a `.git` directory, and make a linked worktree of the clone with `_make_worktree`. Import `main_checkout_of` from `devops_cli.core.repo`. Assert `main_checkout_of(clone)`, `main_checkout_of(clone / "src")` and `main_checkout_of(clone_worktree)` all equal `clone.resolve()`, and that `main_worktree_root(clone)` and `main_worktree_root(clone_worktree)` still equal `main.resolve()`. On the base the test fails at collection because `main_checkout_of` does not exist.
  - Verification: `$ uv run pytest -n 4 tests/core/test_data_dir_worktrees.py` (fails before 1.2, passes after)
- [x] 1.2 Add `main_checkout_of(start_path: Path | str | None = None) -> Path` to `src/devops_cli/core/repo.py`. It returns `_main_checkout_of(find_repo_root(start_path))` and has a docstring that states the repository that holds the path, a workspace clone and a linked worktree. Do not change `main_worktree_root`, `find_repo_root`, `find_top_level_repo_root` or `_main_checkout_of`, and do not change other callers.
  - Verification: `$ uv run pytest -n 4 tests/core/test_data_dir_worktrees.py`
  - Verification: `$ uv run ruff check src/devops_cli/core/repo.py tests/core/test_data_dir_worktrees.py`
  - Verification: `$ uv run mypy src/devops_cli/core/repo.py`

## 2. Use the clone checkout for the mypy lock file and interpreter

Kind: behavior. Reads: `src/devops_cli/ai/review/pipeline.py`, `src/devops_cli/security/mypy.py`, `src/devops_cli/core/repo.py`, `tests/security/test_review_ruff_mypy_evidence.py`. Changes: `src/devops_cli/ai/review/pipeline.py`, `src/devops_cli/security/mypy.py`, `tests/security/test_review_ruff_mypy_evidence.py`.

- [x] 2.1 Write the failing tests first in `tests/security/test_review_ruff_mypy_evidence.py`. Build a workspace folder with `AGENTS.md`, `.git`, `pyproject.toml` and its own `uv.lock`, and a clone at `workspace / "repos" / "owner" / "name"` with `.git`, `pyproject.toml` holding `[tool.mypy]\npython_version = "3.15"`, a different `uv.lock`, `.venv/bin/python` and `canary.py`. Script Ruff for the clone with `_recorded_ruff_sarif(clone)` and a `canary.py` line layout, then run `ReviewPipelineOrchestrator(session_id="mypy-workspace-clone", target_dir=clone, tool_executor=scanner_fake)._run_review_evidence(["canary.py"])`. Assert the mypy requests in `scanner_fake.requests` name `clone / ".venv" / "bin" / "python"` as their `program`. Add a second test that calls `run_mypy_scan([clone / "canary.py"], tree=clone, tool_executor=tool_executor_fake)` with no `checkout_root`, and assert `outcome.status == "ran"` and the mypy request names the clone interpreter. Use `isolate_data_dir` where the mypy cache needs it. On the base both cases resolve the workspace, compare different `uv.lock` files and produce a `coverage_gap` with no mypy request.
  - Verification: `$ uv run pytest -n 4 tests/security/test_review_ruff_mypy_evidence.py` (fails before 2.2, passes after)
- [x] 2.2 In `src/devops_cli/ai/review/pipeline.py`, change the local import at line 2522 and set `checkout_root = main_checkout_of(self.target_dir) if self.target_dir else None` at line 2536. In `src/devops_cli/security/mypy.py`, import `main_checkout_of` in place of `main_worktree_root` at line 26 and set `effective_checkout = checkout_root if checkout_root is not None else main_checkout_of(tree)` at line 247. Update the `run_mypy_scan` docstring sentence that names the fallback checkout.
  - Verification: `$ uv run pytest -n 4 tests/security/test_review_ruff_mypy_evidence.py`
  - Verification: `$ uv run ruff check src/devops_cli/ai/review/pipeline.py src/devops_cli/security/mypy.py tests/security/test_review_ruff_mypy_evidence.py`
  - Verification: `$ uv run mypy src/devops_cli/ai/review/pipeline.py src/devops_cli/security/mypy.py`

## 3. Use the clone repository name for cited code

Kind: behavior. Reads: `src/devops_cli/ai/review/cited_code.py`, `src/devops_cli/core/repo.py`, `tests/ai/review/test_cited_code.py`. Changes: `src/devops_cli/ai/review/cited_code.py`, `src/devops_cli/ai/review/pipeline.py`, `tests/ai/review/test_cited_code.py`.

- [x] 3.1 Write the failing test first in `tests/ai/review/test_cited_code.py`. Build a workspace folder with `AGENTS.md` and `.git`, a clone at `workspace / "repos" / "owner" / "name"` with `.git`, `pyproject.toml`, `runner.py` and its own `.git` directory, and a linked worktree of the clone with a `.git` file that names the clone git directory and a `commondir` file in that git directory. Save a review of the clone and one of the worktree with `ReviewPipelineOrchestrator.generate_consolidated_report`, and read `findings.json`. Assert that `project` is `"name"` and `file` is `"runner.py"`. On the base they are `workspace` and a path that starts with `repos/owner/`.
  - Verification: `$ uv run pytest -n 4 tests/ai/review/test_cited_code.py` (fails before 3.2, passes after)
- [x] 3.2 In `src/devops_cli/ai/review/cited_code.py`, import `main_checkout_of` in place of `main_worktree_root` at line 21, change `project=main_worktree_root(root).name` to `project=main_checkout_of(root).name` at line 47, and update the `cited_code` docstring sentence about the project name. In `src/devops_cli/ai/review/pipeline.py`, pass `find_repo_root(self.target_dir)` to `record_cited_code`.
  - Verification: `$ uv run pytest -n 4 tests/ai/review/test_cited_code.py`
  - Verification: `$ uv run ruff check src/devops_cli/ai/review/cited_code.py tests/ai/review/test_cited_code.py`
  - Verification: `$ uv run mypy src/devops_cli/ai/review/cited_code.py`

## 4. Integration checks

Kind: other. Reads: `openspec/changes/11838-use-the-lock-file-and-name/.openspec.yaml`. Changes: none.

- [x] 4.1 Run the targeted tests together and the source checks.
  - Verification: `$ uv run pytest -n 4 tests/core/test_data_dir_worktrees.py tests/security/test_review_ruff_mypy_evidence.py tests/ai/review/test_cited_code.py`
  - Verification: `$ uv run ruff check src/devops_cli/core/repo.py src/devops_cli/ai/review/pipeline.py src/devops_cli/security/mypy.py src/devops_cli/ai/review/cited_code.py tests/core/test_data_dir_worktrees.py tests/security/test_review_ruff_mypy_evidence.py tests/ai/review/test_cited_code.py`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 11838-use-the-lock-file-and-name` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/core/test_data_dir_worktrees.py tests/security/test_review_ruff_mypy_evidence.py tests/ai/review/test_cited_code.py` and post the passed test counts in one comment on #11838.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
