# Tasks

## Criteria

- A test: SIGTERM comes at a random point while the main thread ends a call with a private folder. The handler returns, the stop of the children still runs, and no private folder stays.

## 1. No handler waits on a lock of the child registry

Kind: behavior.

- [x] 1.1 Add the support module `tests/support/sigterm_children.py`. It holds the fresh-interpreter program that races SIGTERM against the end of a call with a private folder, and the run that reads its outcome. Add the failing test `test_a_kill_while_the_main_thread_removes_a_private_folder_leaves_no_child_and_no_folder` to `tests/core/test_process_contract.py`. The `SigtermExport` test of the same race is task 1.1 of change `9816-sigterm-child-stop`.
  - Verification: `$ uv run pytest -n 4 -q tests/core/test_process_contract.py`
- [x] 1.2 In `src/devops_cli/core/process.py`, delete `_CHILD_STOP_LOCK` and its nine `with` blocks. Read each registry with one `dict.copy()`, and write it with one store, one `pop` or one `clear`. Make `_private_tmpdir` remove its folder before it drops the record. Rewrite the comment on `_LIVE_CHILDREN` and the docstrings of the registry functions and of `stop_children`. Add to the docstring of `src/devops_cli/roadmap/attempt_kill.py` that the stop takes no lock.
  - Verification: `$ uv run pytest -n 4 -q tests/roadmap/test_attempt_kill.py tests/core/test_process.py tests/core/test_process_contract.py`

## 2. The architecture document says that the stop takes no lock

Kind: other.

- [x] 2.1 In section 3 of `ARCHITECTURE.md`, add to the bullet "Process groups" that the SIGTERM stop takes no lock (#9818).
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
