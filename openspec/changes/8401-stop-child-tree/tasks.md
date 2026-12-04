# Tasks

## 1. Test doubles beneath the runner

Kind: other.

- [x] 1.1 Add `popen_answering` to `tests/support/fakes/process.py`, and move `faked_children`, `GitHubFake.answer_children`, `openspec_fake`, the recorder of `_record_runs`, the recorder of `tests/git/test_repos_worktrees_reclaim.py`, the `gh auth token` answer of `tests/github/test_github_session.py` and the env capture of `tests/telemetry/test_trace_propagation.py` onto it. Move `cluster_jobs` and the audit answers of `tests/commands/test_ci_maintain.py` onto `process_fake`. `GitFake` gives other programs to an installed adapter.
  - Verification: `$ uv run pytest -n 4 tests/core tests/github tests/openspec tests/git/test_repos_worktrees_reclaim.py tests/telemetry/test_trace_propagation.py tests/commands/k8s/test_k8s_run_job.py tests/roadmap/implement/test_roadmap_implement_outside.py tests/commands/test_ci_maintain.py`

## 2. Stop of the child tree

Kind: behavior.

- [x] 2.1 Add the escaped grandchild, the no-hang script and the `escapes` watch to `tests/support/hung_children.py`, and the failing tests of `tests/core/test_process.py`: a token child and a child with no token with a grandchild in another session, a Ctrl+C, a child and a grandchild that ignore SIGTERM, the record of a timed-out and a failed checked call, and a child that exits before its timeout. Add the contract case of the Popen adapter to `tests/core/test_process_contract.py`.
  - Verification: `$ uv run pytest -n 4 tests/core/test_process.py tests/core/test_process_contract.py`
- [x] 2.2 Add psutil and types-psutil, the `TID251` ban, `_run_child`, `_stop_tree` and `_record_outcome` to `src/devops_cli/core/process.py`, and delete `_run_in_own_session` and `_interrupt_group`. Give psutil an empty process table in the floor, with the `process_table` mark for the tests that walk a real tree.
  - Verification: `$ uv run pytest -n 4 tests/core tests/github tests/openspec tests/roadmap/stage tests/roadmap/project_review/test_review_openspec.py tests/roadmap/test_roadmap_run_row_faults.py tests/roadmap/implement/test_roadmap_implement_outside.py tests/commands/k8s/test_k8s_run_job.py tests/commands/test_ci_maintain.py tests/telemetry/test_trace_propagation.py tests/git/test_repos_worktrees_reclaim.py tests/invariants`
  - Verification: `$ uv run ruff check . --select TID251`
  - Verification: `$ ! git grep -nE "_interrupt_group|_run_in_own_session" -- src/devops_cli/core tests ':!tests/fixtures'`

## 3. Documents

Kind: documents.

- [x] 3.1 Give the new stop order in `ARCHITECTURE.md` and `SECURITY.md`, the Popen adapter and the `process_table` mark in `docs/TESTING.md`, the sync grace in the comment of `DEFAULT_SHELL_STOP_GRACE_SECONDS`, the reason of the group comment in `tests/core/test_process.py`, the module docstring of `tests/support/fakes/openspec.py`, and one Status History line in ADR 0007.
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_adr_records.py`

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
