# Tasks

## 1. Behavior

- [x] 1.1 Add failing contract tests verifying removed modules, options, and `devops scan fix`
  - Verification: `$ uv run pytest tests/security/test_scan_report.py`
- [x] 1.2 Delete `suppression.py`, `dependency_remediator.py`, `scan fix`, `--suppress`, and related helpers, tests, and MCP entries
  - Verification: `$ uv run pytest tests/security tests/commands/test_scan_dry_run.py tests/commands/test_scan_injection.py tests/ai/mcp`

## 2. Documents

- [x] 2.1 Regenerate CLI and MCP documentation and update OpenSpec specs
  - Verification: `$ uv run devops docs check && uv run devops openspec check`
