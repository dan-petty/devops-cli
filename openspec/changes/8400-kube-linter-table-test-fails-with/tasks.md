# Tasks

## 1. Make the kube-linter table test independent of the shell

Kind: other. Reads: `tests/output/test_output.py`, `tests/conftest.py`, `src/devops_cli/output/console.py`, `tests/output/__snapshots__/test_output.ambr`. Changes: `tests/output/test_output.py`.

- [ ] 1.1 In `test_the_kube_linter_table_names_each_check` (`tests/output/test_output.py:947`), add `monkeypatch` to the signature, set `FORCE_COLOR` to `1` and `GITHUB_ACTIONS` to `true` with `monkeypatch.setenv` before the console is built, and replace the `get_console(file=buf, color_system=None, width=300)` call with `Console(file=buf, color_system=None, width=300, force_terminal=False)`. Import `Console` from `rich.console` inside the function, as the other tests of the file do at `tests/output/test_output.py:869` and `:922`. Say in the docstring that the test builds its own console, so the colour mode and the width of the shell do not reach the table. Keep both assertions.
  - Verification: `$ FORCE_COLOR=1 GITHUB_ACTIONS=true uv run pytest tests/output/test_output.py::test_the_kube_linter_table_names_each_check -n0` reports 1 passed
  - Verification: `$ env -u FORCE_COLOR -u GITHUB_ACTIONS uv run pytest tests/output/test_output.py::test_the_kube_linter_table_names_each_check -n0` reports 1 passed
- [ ] 1.2 Prove that the guard fails without the fix. With the two `monkeypatch.setenv` lines in place, restore the `get_console(file=buf, color_system=None, width=300)` call for one run, run `env -u FORCE_COLOR -u GITHUB_ACTIONS uv run pytest tests/output/test_output.py::test_the_kube_linter_table_names_each_check -n0`, see `1 failed` at `tests/output/test_output.py:961`, and put the explicit `Console` back.
  - Verification: `$ env -u FORCE_COLOR -u GITHUB_ACTIONS uv run pytest tests/output/test_output.py::test_the_kube_linter_table_names_each_check -n0` reports 1 passed after the restore
  - Verification: `$ git diff --exit-code origin/main -- tests/output/__snapshots__/test_output.ambr` exits 0
- [ ] 1.3 Run the file and the checks of the edit.
  - Verification: `$ uv run devops ci test tests/output/test_output.py` passes
  - Verification: `$ uv run ruff check tests/output/test_output.py` passes
  - Verification: `$ make lint` passes

## Criteria

- The issue asks that the test passes in a shell that sets `FORCE_COLOR=1` and `GITHUB_ACTIONS=true` (task 1.1, first verification), and that a guard sets both variables and fails on the base without the fix. On the base of `origin/main`, `FORCE_COLOR=1 GITHUB_ACTIONS=true uv run pytest tests/output/test_output.py::test_the_kube_linter_table_names_each_check -n0` reports `1 failed` at `tests/output/test_output.py:961`. Task 1.2 shows the same failure with the two variables set by the test itself, when the console construction loses `force_terminal=False`.
- The stored snapshot stays. The explicit console writes the same 537 characters as the current call, so `buf.getvalue() == snapshot` passes and `tests/output/__snapshots__/test_output.ambr` is unchanged.
- The implementation edits `tests/output/test_output.py` only. No path under `src/` changes, so the pull request needs no tuicr review bullet.
