# Design: #8318

## Context

`devops scan report` runs configured security scanners, correlates findings, and enforces `--fail-on`. Ignore entries in `.trivyignore.yaml`, `*-ignore.yaml`, and `osv-scanner.toml` expire after fixed UTC calendar dates without warning before the day they lapse.

## Goals / Non-Goals

- **Goals:**
  - Read `.trivyignore.yaml` (`misconfigurations` and `vulnerabilities` lists), any root `*-ignore.yaml`, and `osv-scanner.toml` (`IgnoredVulns`) strictly read-only.
  - List entries ending within 3 UTC calendar days or already ended (`(expires_on - today).days <= 3`), showing finding ID, ISO date, and first `#<number>` tracking issue (or `none`).
  - Exit 1 in `devops scan report` when any entry ends within 1 UTC day and has not ended (`0 <= days_left <= 1`), while still listing ended entries (`days_left < 0`) with exit 0 so current CI stays green (#8699 handles ended entries separately).
  - Replace the manual `git grep` and `effectiveUntil` instructions in `SECURITY.md` and `docs/ROUTINE_TASKS.md` with `devops scan report`.
- **Non-Goals:**
  - Modifying ignore files automatically or failing on already-ended entries (#8699).
  - Adding a new CLI subcommand outside `devops scan report`.

## Decisions

1. **Isolate parsing and date comparison in `src/devops_cli/security/ignore_expiry.py`:** Pure Python using stdlib `tomllib` and `yaml.safe_load`, parameterized on `today: date | None = None` so unit tests run deterministically without mutating clock globals.
2. **UTC calendar-day arithmetic:** Parse `date` / `datetime` / ISO strings in UTC and subtract `today` (`(expires_on - today).days`) so results are identical across host timezones.
3. **Preserve `ScanReport.as_dict()` shape and gate order:** Render `"Ignore entries ending soon"` in `scan_report`, attach `"expiring_ignores"` in serialized command output, and exit 1 after `_enforce_gate` when `ignore_report.exit_code != 0`.

## Rejected alternatives

- **Exit 1 on already-expired entries immediately:** Rejected because `.trivyignore.yaml` on `main` holds entries expired before 2026-12-05, which would fail `test_the_scan_report_runs_bandit_on_this_repository_with_the_gate_s_config` (`tests/commands/test_security_bandit.py:232`) and CI immediately (#8699 tracks that change).
- **Parse TOML with regex:** Rejected because regex breaks on TOML comments, multiline strings, or reordered keys; stdlib `tomllib` handles valid TOML natively.
- **Fail on missing `#<number>` issue ref:** Rejected because only entries ending within 1 day set exit 1; entries without a ref show `none`.
