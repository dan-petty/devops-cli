# Tasks

## 1. Behavior

- [x] 1.1 Update tests in `tests/security/test_ignore_expiry.py` and `tests/commands/test_scan.py` to expect exit `1` for ended ignore entries on active scanners and exit `0` otherwise
  - Verification: `$ uv run pytest -q tests/security/test_ignore_expiry.py tests/commands/test_scan.py`
- [x] 1.2 Update `IgnoreExpiryEntry.is_urgent` and `IgnoreExpiryReport.exit_code` in `src/devops_cli/security/ignore_expiry.py`
  - Verification: `$ uv run pytest -q tests/security tests/commands/test_scan.py`

## 2. Documents

- [x] 2.1 Update `SECURITY.md` and `docs/ROUTINE_TASKS.md`, validate OpenSpec, and run `make lint` and `devops test fail-to-pass`
  - Verification: `$ npm exec --offline -- openspec validate --all --strict && make lint`
