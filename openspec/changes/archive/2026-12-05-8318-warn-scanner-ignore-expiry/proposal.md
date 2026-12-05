# Proposal: #8318

## Why

Scanner ignore entries expire silently, causing main-branch security scans to fail when unrenewed (#8318). Currently checking expiry dates requires manual searches (`git grep -n 'expired_at:' -- '.*-ignore.yaml' .trivyignore.yaml` and inspecting `osv-scanner.toml`) documented in `SECURITY.md` and `docs/ROUTINE_TASKS.md`.

## What Changes

1. Add a read-only scanner ignore expiry reader in `src/devops_cli/security/ignore_expiry.py` reading `.trivyignore.yaml`, `*-ignore.yaml`, and `osv-scanner.toml`, collecting entries ending within 3 UTC calendar days or already ended (`expired_at` / `effectiveUntil`) with finding ID, end date, and first `#<number>` tracking issue (or `none`), and computing exit status 1 when any entry ends within 1 UTC day and has not yet ended.
2. Integrate the `"Ignore entries ending soon"` section into `devops scan report` (`src/devops_cli/commands/scan.py`), printing the table (and including `expiring_ignores` in serialized output) and exiting 1 when urgent entries exist.
3. Update `SECURITY.md` and `docs/ROUTINE_TASKS.md` to reference `uv run devops scan report` instead of the manual grep and `effectiveUntil` search.

## Capabilities

- `security-scan-surface`

## Impact

- Code: `src/devops_cli/security/ignore_expiry.py` (new), `src/devops_cli/commands/scan.py`
- Docs: `SECURITY.md`, `docs/ROUTINE_TASKS.md`
- Tests: `tests/security/test_ignore_expiry.py` (new), `tests/commands/test_scan.py`
- Follow-up: #8699 tracks exiting non-zero for already-expired entries.

## Feasibility

Confirmed in `w-8318`: `.trivyignore.yaml` holds `misconfigurations` and `vulnerabilities` with `expired_at` dates and `#N` issue refs; `osv-scanner.toml` holds `[[IgnoredVulns]]` with `effectiveUntil` and `reason`; `src/devops_cli/commands/scan.py:scan_report` renders the table and enforces exit status; `SECURITY.md:106` and `docs/ROUTINE_TASKS.md:46` hold the manual grep instructions.

## Existing Tool Considered

Trivy and `osv-scanner` apply ignore expirations with no advance warning, and Renovate does not read ignore files (`alternatives.verdict: none` in #8318; estimated cost: ~40,000 tokens and ~1.5 hours to build using `yaml.safe_load` and `tomllib`).
