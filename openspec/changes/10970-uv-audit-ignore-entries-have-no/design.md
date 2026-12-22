# Design

## Context

See `proposal.md` - Why.

`src/devops_cli/security/ignore_expiry.py` collects expiring entries through `collect_expiring_ignores` (`src/devops_cli/security/ignore_expiry.py:205`). It reads the files that `_ignore_files` (`src/devops_cli/security/ignore_expiry.py:185`) selects from `_IGNORE_FILE_SCANNERS` (`src/devops_cli/security/ignore_expiry.py:22`) and from `*{_CUSTOM_IGNORE_SUFFIX}` (`src/devops_cli/security/ignore_expiry.py:26`). `_read_ignore_file` (`src/devops_cli/security/ignore_expiry.py:196`) sends every `.toml` file to `_read_osv_ignores` (`src/devops_cli/security/ignore_expiry.py:162`). `_parse_entry` (`src/devops_cli/security/ignore_expiry.py:119`) applies the 3 UTC day window of `_WARNING_DAYS` (`src/devops_cli/security/ignore_expiry.py:15`) and `_parse_utc_date` (`src/devops_cli/security/ignore_expiry.py:77`) reads a date or timestamp. `IgnoreExpiryReport.exit_code` (`src/devops_cli/security/ignore_expiry.py:72`) returns 1 when an entry has `days_left` of 1 or less.

`devops scan report` calls `evaluate_ignore_expiry` with the selected scanners at `src/devops_cli/commands/scan.py:881`, renders the entries through `_render_expiring_ignores` (`src/devops_cli/commands/scan.py:640`) and exits with `ignore_report.exit_code` at `src/devops_cli/commands/scan.py:905`.

`UvAuditScanner` names itself `uv-audit` at `src/devops_cli/security/uv_audit.py:121`, but `_create_default_scanners` (`src/devops_cli/security/registry.py:17`) lists 13 scanners and omits it, and `global_scanner_registry` loads them at `src/devops_cli/security/registry.py:102`. Thus `devops scan report` reads no ignore entry of `uv audit` and `pyproject.toml` holds the date only in a comment (`pyproject.toml:416`).

## Goals / Non-Goals

**Goals:**

- Read a machine-readable expiry date for each `uv audit` ignore entry from `pyproject.toml` in `devops scan report`, with the existing 3 UTC day list rule and exit 1 rule.
- Give GHSA-rr9w-vmjp-9cg9 one source for its date, in the same file that uv reads.
- State in `SECURITY.md` how the date is read and which command reports the entry.

**Non-Goals:**

- Register `uv-audit` in `global_scanner_registry`. That changes the scanners and findings of every report.
- Change the `uv audit` command, its options, or the behavior of uv.
- Add a new command, option, exit rule or dedicated failing check.
- Read expiry dates for scanners other than `uv audit` from `pyproject.toml`, or read an ancestor `pyproject.toml` above the target root.
- Send a feature request to uv in this pull request.

## Decisions

### Decision: `[[tool.devops.uv-audit-ignore-expiry]]` rows in `pyproject.toml`

A row holds `id`, `expired_at` and `statement`. The reader reads `pyproject.toml` at the root with `tomllib`, collects the string IDs of `[tool.uv.audit]` `ignore` and `ignore-until-fixed`, and for each row whose `id` is in that set passes `id`, `expired_at` and `statement` to `_parse_entry` with `source="pyproject.toml"`. The row uses the existing array-of-tables form so several ignores each have their own row, and the existing `_parse_entry` keeps the 3-day window, the `#N` extraction and the source naming. The ID stays in `[tool.uv.audit]` because uv reads it there (`uv audit --help` lists `--ignore` and `--ignore-until-fixed`, uv 0.13.15). A row whose `id` is not in the ignore arrays is skipped: uv does not ignore that finding, so the row has no entry to expire.

### Decision: Read the table at the target root in every report

`collect_expiring_ignores` reads `root / "pyproject.toml"` when the file exists, after the files from `_ignore_files` and before the existing sort (`src/devops_cli/security/ignore_expiry.py:205`). It does not gate this on `scanners`, because `_create_default_scanners` (`src/devops_cli/security/registry.py:17`) does not register `uv-audit`, so a gate on the scanner set gives no signal. The report is the renewal signal that `SECURITY.md:113` names. The sort key `(expires_on, finding_id, source)` keeps the output order stable.

### Decision: Keep the existing report as the signal

The report already lists entries that end within 3 UTC days or have ended and exits 1 at 1 UTC day or an ended entry (`src/devops_cli/security/ignore_expiry.py:15`, `:16`, `:72`; `src/devops_cli/commands/scan.py:905`). The change adds no second signal and no new exit rule.

### Decision: Move the date of GHSA-rr9w-vmjp-9cg9 into the table

Add the row with `id = "GHSA-rr9w-vmjp-9cg9"`, `expired_at = "2026-12-25"` and `statement` naming pillow 13.0.0 and `(#10969)`. Remove the date from the `[tool.uv.audit]` comment and keep the package, pinned version and tracking issue there. One source for the date cannot drift.

### Decision: State the table in `SECURITY.md`

Change the `uv audit` rules in "What the agent does" (`SECURITY.md:108`) and "Renewal" (`SECURITY.md:113`) to name `[[tool.devops.uv-audit-ignore-expiry]]`, `expired_at` in `YYYY-MM-DD` UTC date format, and `uv run devops scan report`. Remove the sentence that the report does not read `uv audit` entries.

## Rejected alternatives

- **Use `uv-audit-ignore.yaml` as a `<name>-ignore.yaml` file.** `_ignore_files` (`src/devops_cli/security/ignore_expiry.py:185`) selects a custom suffix file only when its prefix is in `scanners` (`src/devops_cli/security/ignore_expiry.py:191`), and `_create_default_scanners` (`src/devops_cli/security/registry.py:17`) omits `uv-audit`. `_read_ignore_file` would also send `.yaml` to `_read_yaml_ignores` (`src/devops_cli/security/ignore_expiry.py:196`), so the file would not be read in a default report. The file would duplicate the IDs that uv reads in `pyproject.toml`.
- **Register `uv-audit` and use `uv-audit-ignore.yaml`.** `devops scan report` would then run `uv audit` on every scan (`src/devops_cli/commands/scan.py:881` passes the selected set to `scan_all` and to `evaluate_ignore_expiry`), which changes report findings and gates beyond #10970. `tests/security/test_scanner_base_and_registry.py:260` asserts that the default registry holds 13 scanners.
- **Gate the `pyproject.toml` reader on `uv-audit` in the scanner set.** `_create_default_scanners` (`src/devops_cli/security/registry.py:17`) does not register `uv-audit`, so a default report would never read the table and the gap stays.
- **Keep the date only in the `pyproject.toml` comment.** uv 0.13.15 takes only a finding ID (`uv audit --help`: `--ignore <IGNORE>` and `--ignore-until-fixed <IGNORE_UNTIL_FIXED>`), and the `tomllib` reader (`src/devops_cli/security/ignore_expiry.py:162`) drops comments. That is the current gap (#10970).
- **Add a separate failing check.** The report already exits 1 for an entry within 1 UTC day or ended (`src/devops_cli/security/ignore_expiry.py:72`; `src/devops_cli/commands/scan.py:905`). A second check duplicates the signal and fails on a report-only condition.
- **Wait for a uv expiry option.** The alternatives check of 2026-12-22 records `Tool: none found`; a feature request gives no signal today.

## Risks / Trade-offs

- [The reader reads only `pyproject.toml` at the target root, not an ancestor that uv may find] → Keep the reported scope to the target root, as the spec states; the routine renewal command runs at the repository root (`SECURITY.md:113`).
- [A malformed `pyproject.toml` raises the TOML decode error] → The reader follows `_read_osv_ignores` (`src/devops_cli/security/ignore_expiry.py:162`), which also raises on malformed TOML. The repository `pyproject.toml` passes `uv` and `tomllib` parsing.
- [The new code adds to `ignore_expiry.py` until uv holds a date] → The reader is about 20 lines and reuses `_parse_entry`; the proposal records the cost and the `pyproject.toml` row gives the exit path when a fixed release exists.

## Open Questions

None. The chosen table shape, target-root lookup and existing report signal answer the design questions.
