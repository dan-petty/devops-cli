---
applies_to:
  - "pkg:pypi/ruff"
sources:
  - "https://astral.sh/ruff"
  - "https://mypy.readthedocs.io/"
  - "https://docs.pytest.org/"
reviewed: "2026-10-15"
tags:
  - "ruff"
  - "mypy"
  - "pytest"
---

# Knowledge Base: Ruff, Mypy & Pytest (Python Engineering Quality Suite)

## 1. Overview & Purpose

The Python engineering quality suite in `devops-cli` comprises three modern, industry-standard tools:
1. **Ruff**: An extremely fast Python linter and code formatter written in Rust, replacing Flake8, Black, isort, and pyupgrade.
2. **Mypy**: The static type checker for Python, configured in strict mode (`--strict`) to guarantee 100% type safety and catch subtle runtime bugs.
3. **Pytest**: The feature-rich testing framework, paired with `pytest-xdist` for multi-core parallel test execution, `pytest-cov` for branch coverage analysis, and `pytest-mock`.

---

## 2. Usage Information & Architecture

Read each value in [`pyproject.toml`](../../../../../../pyproject.toml). This manual does not repeat it.

- **Ruff Configuration**:
  - `[tool.ruff]` sets the target Python version and the line length limit.
  - `[tool.ruff.lint]` sets the selected and the ignored rules. Its comments give the reasons.
- **Mypy Strict Configuration**:
  - `[tool.mypy]` sets strict mode, the Python version and the plugins.
- **Pytest Parallel Execution**:
  - `addopts` in `[tool.pytest.ini_options]` sets the number of `pytest-xdist` workers and how they share the tests.
- **CI Quality Gate**: Unified under `make lint` (the hooks `ruff-check`, `ruff-format` and `mypy`) and `make test`.

---

## 3. Common & Advanced Commands

### Quality Commands
```bash
# Execute every hook over all files
make lint

# Execute unit tests with optional verbosity and filtering
uv run pytest -n 4 -v -k "test_server"

# Run Ruff linter with automatic fix
uv run ruff check --fix .

# Run Ruff formatter in fix mode
uv run ruff format .

# Run strict Mypy type check
uv run mypy
```

### Direct Tool Invocations via `uv`
```bash
# Fast lint check on modified files
uv run ruff check path/to/file.py

# Format files
uv run ruff format path/to/file.py

# Typecheck modified modules with strict type inference
uv run mypy src/devops_cli/server src/devops_cli/commands/serve.py

# Run targeted pytest on specific file with parallel workers
uv run pytest -n 4 tests/test_server.py

# Run tests and generate HTML coverage report
uv run pytest --cov=src/devops_cli --cov-report=html:coverage_html
```

---

## 4. Best Practice Guidance

1. **Progressive Verification**: During active coding loops, run isolated checks (`uv run ruff check <file>`, `uv run pytest <test_file>`); the pre-push hook runs the fast static checks, and the required checks of CI run the full gate before a merge.
2. **Modern Python Idioms** (`requires-python` in `pyproject.toml` names the lowest version):
   - Use `from __future__ import annotations`.
   - Use union syntax `A | B` instead of `Union[A, B]` or `Optional[T]`.
   - Use standard collections `list[str]`, `dict[str, Any]`, `set[int]`.
3. **Test Conventions**: What devops-cli's tests may double, where they go and what they assert is set in [`docs/TESTING.md`](../../../../../../docs/TESTING.md).
   - Use `tmp_path` fixtures for filesystem tests to prevent state leakage.
4. **Zero Flakiness**: Ensure tests never depend on wall-clock timings or non-deterministic dictionary iterations.

---

## 5. Security Recommendations & Zero-Trust Policies

- **No Secrets in Test Code**: Never use real user tokens or live cloud endpoints in test fixtures.
- **Coverage Enforcement**: Keep line coverage at or above the floor (`fail_under` in `pyproject.toml`) across all core CLI command modules and security subsystems, and cover the changed lines of every pull request.

---

## 6. General Standards & Reference Guidelines

- **Config File**: All tool configurations reside centrally in [`pyproject.toml`](../../../../../../pyproject.toml).
- **Test Conventions**: Where devops-cli's tests go, how they are named and what they may double is set in [`docs/TESTING.md`](../../../../../../docs/TESTING.md).

---

## 7. Official References & Published Artifacts

- **Ruff Homepage**: [astral.sh/ruff](https://astral.sh/ruff) | [github.com/astral-sh/ruff](https://github.com/astral-sh/ruff)
- **Mypy Homepage**: [mypy-lang.org](https://mypy-lang.org/) | [github.com/python/mypy](https://github.com/python/mypy)
- **Pytest Homepage**: [pytest.org](https://docs.pytest.org/) | [github.com/pytest-dev/pytest](https://github.com/pytest-dev/pytest)
- **Official PyPI Packages**:
  - [pypi.org/project/ruff](https://pypi.org/project/ruff/)
  - [pypi.org/project/mypy](https://pypi.org/project/mypy/)
  - [pypi.org/project/pytest](https://pypi.org/project/pytest/)
- **Static checks of the repository**: [.pre-commit-config.yaml](../../../../../../.pre-commit-config.yaml)
