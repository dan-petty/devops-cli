# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Write failing tests in `tests/infra/test_infra_drift_all.py` and `tests/commands/test_infra_drift.py` for shallow-cloning a missing checkout, continuing after a first-repo clone error (exit 1 printing repo + error), and `--detailed-exitcode` (0 vs 2 on drift, 0 clean, 1 failed)
  - Verification: `$ uv run pytest tests/infra/test_infra_drift_all.py tests/commands/test_infra_drift.py -q`
- [x] 1.2 Add `depth` to `clone_argv`/`clone_repo`, clone missing checkouts and isolate clone failures in `run_drift_all`, and add `--detailed-exitcode` in `src/devops_cli/commands/infra.py` and `src/devops_cli/lang/en/help.py`
  - Verification: `$ uv run pytest tests/infra/test_infra_drift_all.py tests/commands/test_infra_drift.py -q`

## 2. Documents

Kind: other.

- [x] 2.1 Update `k8s/README.md`, `docs/CLUSTER.md`, and run `uv run devops docs generate` + `uv run devops docs check` + `uv run devops openspec validate --all --strict`
  - Verification: `$ uv run devops docs check && uv run devops openspec validate --all --strict`
