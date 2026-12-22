# Proposal

## Why

SECURITY.md, "A finding with no fix", asks for an ignore entry that expires by itself after 3 UTC days. `uv audit` 0.13.15 takes an ignore only as a finding ID through `--ignore`, `--ignore-until-fixed`, or the same keys under `[tool.uv.audit]` of `pyproject.toml`, and holds no expiry date. The entry for GHSA-rr9w-vmjp-9cg9 (#10968 closed as completed) keeps its date only in a comment that no tool reads, and its tracking issue is #10969 (open). An entry of `uv audit` can thus stay past its date and past the 14-day limit with no signal (#10970).

## What Changes

- Add a reader in `src/devops_cli/security/ignore_expiry.py` for `[[tool.devops.uv-audit-ignore-expiry]]` rows in `pyproject.toml`. Each row holds `id`, `expired_at` and `statement`; the reader joins a row by `id` with the `ignore` and `ignore-until-fixed` arrays of `[tool.uv.audit]`, and reads the table at the target root in every report, whether or not `uv-audit` runs.
- `uv run devops scan report` lists a `uv audit` ignore entry that ends within 3 UTC days or has ended, in the existing `Ignore entries ending soon` row and JSON `expiring_ignores`, and exits 1 when an entry ends within 1 UTC day or has ended. The command, its options and its messages do not change; this is new observable report output, so the change carries a spec delta in `security-scan-surface`.
- Add the `[[tool.devops.uv-audit-ignore-expiry]]` row for GHSA-rr9w-vmjp-9cg9 in `pyproject.toml`, and move its expiry date from the comment of `[tool.uv.audit]` to `expired_at`.
- Change SECURITY.md to say how the expiry date of a `uv audit` ignore entry is read and that `uv run devops scan report` lists the entry when it ends soon or has ended.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `security-scan-surface`: add requirements for the `uv audit` expiry table reader and its 3-day list, urgent exit and skip rules, and change "The row reads all ignore sources" to include the `pyproject.toml` expiry table in every report.

## Impact

- `src/devops_cli/security/ignore_expiry.py`: add the `pyproject.toml` reader and call it from `collect_expiring_ignores`.
- `tests/security/test_ignore_expiry.py`: add tests for the reader, the window and exit rules, stale rows, and the report command.
- `pyproject.toml`: add the expiry row for GHSA-rr9w-vmjp-9cg9 and remove the date from the comment.
- `SECURITY.md`: state the table, `expired_at`, the `YYYY-MM-DD` UTC date format and `uv run devops scan report`.

No dependency, scanner registration, or command option changes. This fits one pull request.

## Feasibility

**Premise verdict:** holds

I confirmed the premise against uv 0.13.15 and the repository:

- `uv --version` prints `uv 0.13.15 (x86_64-unknown-linux-musl)`.
- `uv audit --help` lists `--ignore <IGNORE>` ("Ignore a vulnerability by ID") and `--ignore-until-fixed <IGNORE_UNTIL_FIXED>` ("Ignore a vulnerability by ID, but only while no fix is available"). It lists no expiry date or expiry option.
- `src/devops_cli/security/ignore_expiry.py:22` maps only `.trivyignore.yaml` to `trivy-config` and `osv-scanner.toml` to `osv-scanner`. `_ignore_files` at `src/devops_cli/security/ignore_expiry.py:185` also reads `<name>-ignore.yaml` for a name in `scanners`. `_read_ignore_file` at `src/devops_cli/security/ignore_expiry.py:196` sends each `.toml` path to `_read_osv_ignores` (`src/devops_cli/security/ignore_expiry.py:162`). The module has no reader for `pyproject.toml`.
- `UvAuditScanner` names itself `uv-audit` at `src/devops_cli/security/uv_audit.py:121`. `_create_default_scanners` at `src/devops_cli/security/registry.py:17` lists 13 scanners and omits `uv-audit`. `devops scan report` passes `selected` scanners to `evaluate_ignore_expiry` at `src/devops_cli/commands/scan.py:881`.
- `pyproject.toml:409` holds `[tool.uv.audit]`; line 417 holds `"GHSA-rr9w-vmjp-9cg9"` and line 416 holds the date only in the comment `Expires 2026-12-25`.
- `SECURITY.md:108` gives the comment rule for `uv audit`, and `SECURITY.md:113` says the report does not read the entries of `uv audit`.

## Existing Tool Considered

No open tool covers the need. The alternatives check of 2026-12-22 records `Tool: none found` for uv because a `uv audit` ignore holds no expiry date field, `ignore-until-fixed` stops an entry only when the advisory names a fixed version, and no tool lists a `uv audit` ignore that has ended. A feature request to uv is an option, but it gives no signal today.

The change builds a reader in `src/devops_cli/security/ignore_expiry.py` because the module reads no `pyproject.toml` and sends each `.toml` path to `_read_osv_ignores`. Cost to build, keep, and fix the reader until an upstream option covers the need: about 2,000 tokens and about 1 hour of agent time, including the reader, its tests, the `pyproject.toml` row and the SECURITY.md text. The change deletes no internal code; it adds one reader and one table reader call to the existing module.
