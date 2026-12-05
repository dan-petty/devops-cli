# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for registry entries, `GH_NOUNS`, per-group `--help`, dry-run plans, and agent write guard
  - Verification: `$ uv run pytest -n 0 tests/core/test_passthrough.py tests/commands/test_gh_cmd.py`
- [x] 1.2 Add `require_passthrough_write_access` and approved `REGISTRY` entries in `src/devops_cli/core/passthrough.py`
  - Verification: `$ uv run pytest -n 0 tests/core/test_passthrough.py`
- [x] 1.3 Add argument/dry-run builders, `HELP.gh.*` entries, explicit commands, and `add_typer(..., help=...)` wiring
  - Verification: `$ uv run pytest -n 0 tests/commands/test_gh_cmd.py tests/core/test_cli_group_help.py`

## 2. Documents

- [x] 2.1 Regenerate CLI reference docs and validate OpenSpec & docs
  - Verification: `$ uv run devops docs generate && uv run devops docs check && uv run devops openspec validate 5323-gh-repo-ruleset-var-org`
