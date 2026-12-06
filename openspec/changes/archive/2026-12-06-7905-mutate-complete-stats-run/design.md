# Design

## Decisions

- Compute `_own_common_dir(parent)` lazily inside `_is_nested_by_design` in `src/devops_cli/core/repo.py` so a standalone nested repo (`mutants/` with `.git/` and `pyproject.toml`) short-circuits at `_is_standalone_project` without opening an enclosing linked worktree's `.git` pointer.
- Restore session-scoped process/host-path guards on session teardown in `tests/conftest.py`, restore `tempfile.tempdir` via `monkeypatch.setattr` in `isolate_tempdir` so inner `monkeypatch` overrides unwind in LIFO order, and pass `--snapshot-warn-unused` in `pytest_add_cli_args` plus ASCII explicit parametrize IDs in `tests/output/test_network_table_color.py` so repeated in-process `pytest.main()` calls succeed.
- Copy non-mutated fixture assets (`.ast-grep`, `.claude/settings.json` placed after `.claude/skills`, `.kilocode`, `Makefile`, `package-lock.json`) via `[tool.mutmut].also_copy` so tests that read those inputs pass inside `mutants/`.
- Resolve mutmut `_trampoline_wrapper` closure mutant dicts in `tests/support/call_counts.py` and support mutmut 3.10.0's `mutants_x_load_settings__mutmut` dict name in `tests/ai/spend/test_ai_spend_pricing.py` rather than deselecting call-count behavior tests.
- Deselect only tests in `[tool.mutmut].pytest_add_cli_args_test_selection` that read mutated `src/` files as raw data (`475 MB` AST/tokenizing scans), inspect the stack frame caller (`trampoline`), or rely on git-tracked files / remotes in the checkout.

## Rejected alternatives

- Deselecting all failing tests (including `test_mcp_roadmap_tools.py`, `test_embedding_config_retention.py`, and invariant tests like `test_pr_lifecycle_docs.py`): rejected because fixing lazy `_own_common_dir` and copying `.kilocode` / `package-lock.json` lets those tests run and pass in `mutants/`.
- Moving `mutants/` generation outside the worktree: rejected because `Makefile` and developer workflows run `make mutate` inside the checkout.
