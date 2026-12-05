# Tasks

## 1. Behavior

- [x] 1.1 Add failing `fnmatch` test for `git push --no-verify origin main` and `git commit --no-verify -m x` and updated `permissions.deny` assertion in `tests/commands/test_devcontainer.py`.
  - Kind: behavior.
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/commands/test_devcontainer.py -k claude_settings`
- [x] 1.2 Update `.claude/settings.json` and `src/devops_cli/templates/claude_settings.json.j2` to use `Bash(git push *--no-verify*)` and `Bash(git commit *--no-verify*)`, and verify `.claude/settings.json` matches the template.
  - Kind: behavior.
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/commands/test_devcontainer.py`
- [x] 1.3 Measure the one-sentence-per-line `rumdl check` trial across the 5 busiest hand-written Markdown files over the last 90 days and record counts in the PR body.
  - Kind: behavior.
  - Verification: `$ unset VIRTUAL_ENV && make lint`

## 2. Documents

- [x] 2.1 Verify `openspec validate` and `make lint`.
  - Kind: documents.
  - Verification: `$ unset VIRTUAL_ENV && make lint`
