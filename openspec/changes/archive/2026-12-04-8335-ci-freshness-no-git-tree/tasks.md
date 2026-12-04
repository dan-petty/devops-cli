# Tasks

## 1. Run `devops ci freshness` outside a git work tree

Kind: behavior. Reads: `src/devops_cli/commands/ci.py`, `tests/commands/test_ci_freshness.py`. Changes: `src/devops_cli/commands/ci.py`, `tests/commands/test_ci_freshness.py`.

- [x] 1.1 Add `test_ci_freshness_runs_outside_a_git_work_tree` to `tests/commands/test_ci_freshness.py`: the command runs in a folder outside git with a report and exits 0 with the gauge.
  - Verification: `$ uv run devops ci test tests/commands/test_ci_freshness.py` fails on the base
- [x] 1.2 Add `freshness` to `_SUBCOMMANDS_WITHOUT_GATE_ROOT` in `src/devops_cli/commands/ci.py`.
  - Verification: `$ uv run devops ci test tests/commands/test_ci_freshness.py` passes
