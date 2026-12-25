---
applies_to:
  - "python>=3.14"
sources:
  - "https://github.com/dan-petty/devops-cli"
  - "https://github.com/dan-petty/devops-cli/blob/main/CONTRIBUTING.md"
reviewed: "2026-11-25"
tags:
  - "tasks"
  - "ci"
---

# Knowledge Base Task: Local Quality Gate & Validation

## 1. Overview & Purpose

The quality gate of the repository is the hooks of `.pre-commit-config.yaml` and the targets of the Makefile. `make lint` runs every hook over all files: ruff check, ruff format, mypy, deptry, bandit, uv audit and osv-scanner, actionlint, zizmor, kube-linter, kubeconform, hadolint, docs check, devcontainer validate, uv lock and uv check, openspec validate, and the Vale rule fixtures. `make test` runs the tests with the coverage floor, `make test-bwrap` runs the sandbox contract tests, and `make build` builds the wheel and the sdist. The pre-push hooks run only the fast static checks, so a push goes only when they pass. The required checks of CI (`Static Analysis`, `OpenSpec`, `Tests & Coverage` and `Semantic PR title`) must pass on a pull request before it merges, and the release pull request runs the same checks on each new `main`. A repository with no Makefile or no target gets a warning, never a failure.

---

## 2. Architecture & The Local Quality Gate

```mermaid
flowchart TD
    A[make lint / pre-commit run --all-files] --> E[ruff check]
    A --> F[ruff format]
    A --> G[mypy]
    A --> H[uv-audit and osv-scanner]
    A --> I[actionlint and zizmor]
    A --> J[actionlint and zizmor]
    A --> K[docs-check]
    A --> L[openspec-validate]
    M[make test] --> C[pytest with the coverage floor]
```

---

## 3. Useful Usage Information & Common Commands

### Gate Commands
```bash
# Run every hook over all files
make lint

# Run the tests with the coverage floor
make test

# Run one hook
uv run pre-commit run ruff-check --all-files
uv run pre-commit run docs-check --hook-stage manual --all-files
```

### Progressive Verification Strategy
During active development loops, run isolated, fast checks rather than the full suite:
```bash
# 1. Fast Lint Inspection
uv run ruff check path/to/file.py

# 2. Fast Strict Typecheck
uv run mypy path/to/file.py

# 3. Fast Targeted Unit Test
uv run pytest -n 4 tests/test_feature.py

# 4. Every hook, by hand (the required checks of CI run them before a merge)
make lint
```

---

## 4. Best Practice Guidance

1. **Fix Errors Progressively**: Resolve linting and formatting first, then type checking, then unit tests, and finally documentation sync.
2. **Synchronize Docs**: If the hook `docs-check` reports discrepancies, run `devops docs generate` to regenerate markdown reference files.
3. **Parallel Test Execution**: `make test` runs the full suite with up to one `pytest-xdist` worker for each logical CPU, limited by the free memory. Set `PYTEST_XDIST_AUTO_NUM_WORKERS` for another number. Run `uv run pytest -n 4 <paths>` for a change of a few modules. pytest-timeout fails a test that hangs, so no run stalls on one.
4. **Pre-Commit Enforcement**: Pre-commit hooks run the fast static checks on `git commit`, and the pre-push hooks run the checks that a push needs. Push only when they pass, and never use `--no-verify`.

---

## 5. Security Recommendations & Zero-Trust Policies

- **Lockfile Enforcement**: The hooks `uv-lock-check`, `uv-audit` and `osv-scanner` verify that `uv.lock` and `package-lock.json` are clean, synchronized, and free of known vulnerability advisories.
- **Reporting & Exit Policy**: `pre-commit` runs each hook and exits non-zero when any hook failed. `make lint` shows the diff of a hook that changed a file.

---

## 6. General Standards & Reference Guidelines

- **Gate**: The fast static checks pass before a push, and the required checks of CI pass before a merge. A check that averages over the time limit of AGENTS.md rule 5 is a P0 bug ([docs/TESTING.md](../../../../../../docs/TESTING.md#run-time) gives the limit).
- **Coverage Floor**: The line coverage of `src/devops_cli/` must stay at or above `fail_under` in `pyproject.toml`. A pull request must also cover most of its changed lines (the `Changed-Line Coverage` step of CI).

---

## 7. Official References & Published Artifacts

- **DevOps CLI Repository**: [github.com/dan-petty/devops-cli](https://github.com/dan-petty/devops-cli)
- **Pre-Commit Configuration**: [.pre-commit-config.yaml](../../../../../../.pre-commit-config.yaml)
- **Makefile**: [Makefile](../../../../../../Makefile)
- **GitHub Actions CI Workflow**: [.github/workflows/ci.yml](../../../../../../.github/workflows/ci.yml)
