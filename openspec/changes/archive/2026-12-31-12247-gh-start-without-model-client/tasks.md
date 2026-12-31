# Tasks

- [x] 1. Refuse the model client in the test of the start of `gh` and `pr`, and see the test fail
  - Verification: `$ uv run pytest tests/commands/test_gh_import_and_delegate_duration.py`
- [x] 2. Load `devops_cli.github.metrics` with a lazy import
  - Verification: `$ uv run pytest tests/commands/test_gh_import_and_delegate_duration.py tests/commands/test_gh_cmd.py`
- [x] 3. Count a request with no model client: a lazy import of the client in `devops_cli/ai/client/__init__.py`
  - Verification: `$ uv run pytest tests/commands/test_gh_import_and_delegate_duration.py tests/ai/client`
