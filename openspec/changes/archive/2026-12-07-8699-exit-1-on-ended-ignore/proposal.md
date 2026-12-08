# Proposal: #8699

## Why

`IgnoreExpiryReport.exit_code` (`src/devops_cli/security/ignore_expiry.py`) exits `1` only when an ignore entry ends within 1 UTC day (`0 <= days_left <= 1`) and exits `0` once `expired_at` has passed. The Ignore Entry Renewal routine requires zero entries past their expiry date, so `devops scan report` must exit `1` for ended entries too.

## What Changes

- Update `IgnoreExpiryEntry.is_urgent` (used by `IgnoreExpiryReport.exit_code`) in `src/devops_cli/security/ignore_expiry.py` to return `True` when `self.days_left <= _URGENT_DAYS` (including ended entries with `days_left < 0`).
- Update `SECURITY.md` ("Renewal" and "After 14 days") and `docs/ROUTINE_TASKS.md` ("Ignore Entry Renewal") to document that `devops scan report` exits `1` when an entry ends within 1 UTC day or has ended, and remove the obsolete "follow-up" sentence in `SECURITY.md`.
- Update `tests/security/test_ignore_expiry.py` and add CLI test in `tests/commands/test_scan.py` checking `--scanner trivy` exits `1` and `--scanner bandit` exits `0` on an ended `.trivyignore.yaml` entry.

## Capabilities

### Modified Capabilities
- `security-scan-surface`: Exit `1` in `devops scan report` when any active scanner ignore entry has ended (`days_left < 0`), not only when `0 <= days_left <= 1`.

## Impact

- Gives immediate failing exit code on `devops scan report` when an ignore entry for an active scanner has expired.

## Feasibility

Verified directly at `src/devops_cli/security/ignore_expiry.py:38-74`, `tests/security/test_ignore_expiry.py:66-84`, `SECURITY.md:106-108`, and `docs/ROUTINE_TASKS.md:46`.

## Existing Tool Considered

Reuses the existing ignore-expiry detector and CLI table in `src/devops_cli/security/ignore_expiry.py`; no new tool needed (~15k tokens).
