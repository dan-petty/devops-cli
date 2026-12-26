# Tasks

## 1. The path after the word `token` (behavior)

- [x] 1.1 Write the tests of the two notes, of tokens that look like a path, and of the help text
  - Verification: `$ uv run devops test fail-to-pass --base origin/main`
- [x] 1.2 Leave a path of words as written in `src/devops_cli/security/sanitizer.py`
  - Verification: `$ uv run pytest -n 4 tests/security/test_secret_redaction.py tests/commands/test_devcontainer_export_state.py`

## 2. Documents

- [x] 2.1 Say in the help and in `docs/DEVCONTAINER_USAGE.md` why no option includes a file
  - Verification: `$ uv run devops docs check`
- [x] 2.2 State the rules in the two specs
  - Verification: `$ uv run devops openspec validate --all --strict`
