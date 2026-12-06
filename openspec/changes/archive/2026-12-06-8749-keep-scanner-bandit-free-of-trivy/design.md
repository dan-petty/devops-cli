# Design: #8749

## Context

- `evaluate_ignore_expiry(target)` reads the three ignore sources of the tree whatever scanner runs (`src/devops_cli/security/ignore_expiry.py:176-207`), and `scan_report` calls it after the gate (`src/devops_cli/commands/scan.py:881`) and exits 1 on an urgent entry (`src/devops_cli/commands/scan.py:904-905`).
- `_resolve_selected_scanners` already returns the exact set that runs: the `--scanner` names, or every registered name minus the `--skip` names, and it refuses the two options together (`src/devops_cli/commands/scan.py:775-802`). `scan_report` holds that set in `selected` (`src/devops_cli/commands/scan.py:871-873`).
- The registry holds 13 scanners, and 2 of them own an ignore file in this tree: `trivy` reads `.trivyignore.yaml` and `osv-scanner` reads `osv-scanner.toml`. The tree holds no `*-ignore.yaml` file.
- `trivy config` (`TrivyConfigScanner`) also names `.trivyignore.yaml` when that file exists (`src/devops_cli/security/trivy.py:251-256`), so one file has two readers.

## Goals / Non-Goals

**Goals:**

- The expiry check reads the ignore file of a scanner that runs, and no ignore file of a scanner that does not run.
- The 3 UTC day listing, the 1 UTC day exit 1, the `Ignore entries ending soon` table, the `expiring_ignores` key and the order of the gate and the exit stay as they are.
- `test_the_scan_report_runs_bandit_on_this_repository_with_the_gate_s_config` passes on any live date of `.trivyignore.yaml`.

**Non-Goals:**

- Renewing or resolving the `#3908` entries; that stays with #3908.
- A new command, option, message, JSON key or SARIF field.
- A different window or exit code, and any edit of `.github/workflows/ci.yml`.

## Decisions

1. **One table from ignore file to scanner, beside the reader.**
   `src/devops_cli/security/ignore_expiry.py` gains a module-level table `_IGNORE_FILE_SCANNERS` of `(file name, scanner name)` rows: `(".trivyignore.yaml", "trivy")` and `("osv-scanner.toml", "osv-scanner")`, plus the family `<name>-ignore.yaml` whose scanner is its `<name>`.
   The reader takes the parser from the file's suffix with a `match` (`.toml` reads `IgnoredVulns`, else the YAML sections), so a new ignore file is one table row.
   Only this module reads the table, so CONTRIBUTING.md ("Closed Lists and Standard Parsers") keeps it in that module and not in `config/constants.py`.
2. **The set of scanners is a required keyword argument.**
   `collect_expiring_ignores(target, *, scanners, today=None)` and `evaluate_ignore_expiry(target, *, scanners, today=None)` take `scanners: Collection[str]`.
   A default of "every scanner" would keep the scanner-blind read for the next caller, and that is the defect of the issue.
3. **`.trivyignore.yaml` belongs to `trivy` alone, not to `trivy-config` too.**
   `trivy config` names that file (`src/devops_cli/security/trivy.py:251-256`), but the `Security Scan` step skips `trivy` and keeps `trivy-config` (`.github/workflows/ci.yml:122`).
   A table that named both scanners would keep the three `#3908` entries in the set of that job, and the second failure of the issue stays.
4. **The report passes the set it runs and keeps the order of its checks.**
   `scan_report` passes `selected` at `src/devops_cli/commands/scan.py:881` and keeps the expiry exit after `_enforce_gate` (`src/devops_cli/commands/scan.py:898-905`), so a failed scanner still exits before an ignore entry does.
5. **The `*-ignore.yaml` family keeps its glob and takes the scanner from the name.**
   `secrets-ignore.yaml` belongs to the scanner `secrets`, so the family works for a scanner of that name without another table row.
   The redundant guard `path != trivy_file` goes, because the glob `*-ignore.yaml` never matches `.trivyignore.yaml` (`Path('.trivyignore.yaml').name.endswith('-ignore.yaml')` is `False`).

## Rejected alternatives

- **Map `.trivyignore.yaml` to `trivy` and `trivy-config`:** rejected because `.github/workflows/ci.yml:122` keeps `trivy-config` in the set of the `Security Scan` step, so that step would still exit 1 on the three `#3908` entries, and a probe of 2026-12-06 shows 12 entries with exit 1.
- **Keep the check over every ignore file and relax `tests/commands/test_security_bandit.py`:** rejected because the expiry of `#3908` is real and AGENTS.md rule 5 keeps the check; a relaxed test also hides the next near-expiry entry.
- **A separate expiry function for each scanner:** rejected because it copies the 3-day and 1-day comparison for each of the 13 scanners of `global_scanner_registry.list_scanners()`.
- **Widen the window from 1 to 3 days:** rejected because AGENTS.md rule 5 forbids lowering a threshold that the owner set, and `SECURITY.md` ("A Finding with No Fix") fixes the 3-day life of one entry.
- **Drop the expiry check for Trivy:** rejected because a Trivy scan would then never report an entry that ends soon.

## Risks / Trade-offs

- A report of `trivy-config` alone reads no `.trivyignore.yaml` entry, although `trivy config` names that file (`src/devops_cli/security/trivy.py:251-256`). → The default `devops scan report` runs both scanners, so the daily renewal check of `SECURITY.md:106` still names each entry, and the `#3908` renewal stays with #3908.
- A `*-ignore.yaml` whose name is no registered scanner is read by no report, where today every report reads it. → This tree holds no such file (`Path('.').glob('*-ignore.yaml')` is empty), and `SECURITY.md:106` states that the report reads the ignore file of each scanner that runs.
- A future scanner that reads another scanner's ignore file needs one more table row. → The table sits beside the reader, and a test states the mapping of each row.
