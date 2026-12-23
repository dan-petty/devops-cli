# Tasks

## 1. Behavior

- [x] 1.1 Enable Ruff `S` rules and explicit preview `S4xx` rules in `pyproject.toml`, remove `bandit-src` and `bandit-tests` hooks from `.pre-commit-config.yaml`, `k8s/devops/configmap-branch-gate.yaml`, and `src/devops_cli/roadmap/runner_tools.py`, and annotate the 61 pre-existing sites with `# noqa: SXXX`
  - Verification: `$ uv run ruff check --config pyproject.toml .`
- [x] 1.2 Prove commit-stage Ruff catches a new `subprocess.run(..., shell=True)` in `src/`
  - Verification: `$ printf 'import subprocess\nsubprocess.run("echo hi", shell=True, check=False)\n' | uv run ruff check --config pyproject.toml --stdin-filename src/devops_cli/_probe.py -`
- [x] 1.3 Verify `devops scan report --scanner bandit .` reports no old finding
  - Verification: `$ uv run devops scan report --scanner bandit .`

## 2. Documents and Tests

- [x] 2.1 Update `docs/SDLC.md`, `docs/TESTING.md`, `docs/ROUTINE_TASKS.md`, `k8s/README.md`, `CONTRIBUTING.md`, knowledge-base notes, `.bandit`, `tests/commands/test_security_bandit.py`, and `tests/roadmap/test_roadmap_runner_tools.py`
  - Verification: `$ uv run pytest -n 0 tests/commands/test_security_bandit.py tests/roadmap/test_roadmap_runner_tools.py tests/k8s/test_branch_gate_scripts.py`
- [x] 2.2 Run `devops docs check` and validate OpenSpec change
  - Verification: `$ uv run devops docs check && openspec validate 11113-ruff-s-replace-bandit --strict`
