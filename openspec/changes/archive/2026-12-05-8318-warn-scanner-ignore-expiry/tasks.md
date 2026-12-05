## 1. Ignore expiry reader and scan report section

Kind: behavior. Reads: `src/devops_cli/commands/scan.py`, `.trivyignore.yaml`, `osv-scanner.toml`. Changes: `src/devops_cli/security/ignore_expiry.py`, `src/devops_cli/commands/scan.py`, `tests/security/test_ignore_expiry.py`, `tests/commands/test_scan.py`.

- [x] 1.1 Add failing tests in `tests/security/test_ignore_expiry.py` covering 3-day warnings, 4-day exclusions, 1-day exit 1, ended-entry exit 0, YAML (`misconfigurations` and `vulnerabilities`, `*-ignore.yaml`), `osv-scanner.toml`, read-only (`0444`) files, missing issue refs (`none`), and `devops scan report` output/exit code.
  Verification: `$ uv run pytest -n 0 tests/security/test_ignore_expiry.py -q`
- [x] 1.2 Implement `src/devops_cli/security/ignore_expiry.py` and wire `"Ignore entries ending soon"` output and urgent exit status into `scan_report` in `src/devops_cli/commands/scan.py`.
  Verification: `$ uv run pytest -n 0 tests/security/test_ignore_expiry.py tests/commands/test_security_bandit.py -k "ignore or test_the_scan_report_runs_bandit_on_this_repository_with_the_gate_s_config" -q`

## 2. Update renewal documentation

Kind: docs. Changes: `SECURITY.md`, `docs/ROUTINE_TASKS.md`.

- [x] 2.1 Replace the manual `git grep` / `expired_at:` and `effectiveUntil` instructions in `SECURITY.md` and `docs/ROUTINE_TASKS.md` with `uv run devops scan report` and verify docs check and living specs.
  Verification: `$ uv run devops docs check && ! git grep -nE 'expired_at:|effectiveUntil' -- SECURITY.md docs/ROUTINE_TASKS.md`

## Workflow follow-up

- #8699 tracks failing when ignore entries have already expired.

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
