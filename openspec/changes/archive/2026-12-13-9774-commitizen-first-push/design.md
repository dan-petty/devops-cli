# Design

## Decisions

- **The hook is a local hook with a `bash -c` entry.** The entry holds the range `origin/main..${PRE_COMMIT_TO_REF:-HEAD}`, so bash gives `HEAD` for an unset variable, and runs `cz check` through `uv run --no-sync`, as the other local hooks of the file do.
- **Only the exit code 3 passes.** `cz check` exits 3 when the range holds no commit (`ExitCode.NO_COMMITS_FOUND`, `commitizen/exceptions.py`). The entry passes that code and returns every other code: 14 for an invalid message, and 23 for an unknown revision or another git error.
- **The tests run the entry.** `tests/support/commitizen_branch_hook.py` reads the entry from `.pre-commit-config.yaml` and runs it with `UV_PROJECT` set to the repository, so that `uv run` finds the environment from a throwaway repository. No test asserts a value of the config.

## Rejected alternatives

- **Keep the hook of the commitizen repository and change its `args`.** pre-commit passes `args` with no shell, and `os.path.expandvars` of `commitizen/commands/check.py:48` does not read `${PRE_COMMIT_TO_REF:-HEAD}`: `python3 -c "import os; print(os.path.expandvars('origin/main..\${X:-HEAD}'))"` prints `origin/main..${X:-HEAD}`.
- **Skip the hook when `PRE_COMMIT_TO_REF` is unset.** The owner decided on 2026-12-13 that no hook is skipped. A push of a branch with a bad commit would also pass whenever pre-commit sets no range. The test `test_an_unset_range_checks_head_and_does_not_skip_it` refuses this.
- **Pass every failure of `cz check`.** An unknown revision (exit 23) would pass, so a typo in the range would turn the hook off. The test `test_a_failure_of_cz_other_than_no_commit_found_fails` refuses this.
