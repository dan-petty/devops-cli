# Design: #8989

## Context

- The reader maps one ignore file to one scanner in a module-level table: `(".trivyignore.yaml", "trivy")` and `("osv-scanner.toml", "osv-scanner")`, beside the family `<name>-ignore.yaml` whose scanner is its `<name>` (`src/devops_cli/security/ignore_expiry.py:19-24`).
  `_ignore_files` keeps the row of a scanner in the set that `scan_report` passes as `selected` (`src/devops_cli/security/ignore_expiry.py:184-192`, `src/devops_cli/commands/scan.py:871-881`).
- `trivy fs` reads the plain-text `.trivyignore` of its working directory and runs the scanners `vuln` and `secret` by default: `trivy fs --help` of the installed Trivy 0.77.0 prints `--ignorefile string ... (default ".trivyignore")` and `--scanners strings ... (default [vuln,secret])`.
  Its command names no `--ignorefile` (`src/devops_cli/config/commands.py:80-99`).
- `trivy config` reads `.trivyignore.yaml` when `TrivyConfigScanner.build_command` names it with `--ignorefile` (`src/devops_cli/security/trivy.py:244-259`), and `trivy config` runs the misconfig scanners only (`trivy config --help`).
- The `Security Scan` step of CI runs `uv run devops scan report --sarif .data/scan.sarif --skip bandit,trivy,kubelinter,kubeconform` (`.github/workflows/ci.yml:125-127`), so it runs `trivy-config` and not `trivy`.
- `.trivyignore.yaml` holds a `misconfigurations` section of 4 entries, each with `expired_at: 2027-03-12`, and no `vulnerabilities` section. The image scan action reads the file directly with `--ignorefile` (`.github/actions/image-scan/action.yml:31,57-60`) and is not a scanner of `devops scan report`.
- The reader keeps both YAML sections of the file (`_YAML_SECTIONS`, `src/devops_cli/security/ignore_expiry.py:18,104-115`).

## Goals / Non-Goals

**Goals:**

- The report reads `.trivyignore.yaml` when, and only when, it runs the scanner whose command names the file.
- The 3 UTC day listing, the 1 UTC day exit 1, the `Ignore entries ending soon` table, the `expiring_ignores` key and the order of the gate and the expiry exit stay as they are.
- The `Security Scan` step enforces the renewal rule of `SECURITY.md:106` on the file that it applies.

**Non-Goals:**

- Renewing or judging the entries of `.trivyignore.yaml`, or the 41 open Trivy-config alerts; those stay with #8954.
- A new option, message, JSON key or SARIF field, and any edit of `.github/workflows/ci.yml`.
- A row for the plain-text `.trivyignore`, and a reader for its format.
- A different window or exit code.

## Decisions

1. **Map `.trivyignore.yaml` to `trivy-config` alone.**
   The row becomes `(".trivyignore.yaml", "trivy-config")`, and no row names `trivy` for that file.
   The evidence: `trivy fs` names no `--ignorefile` and reads `.trivyignore` by default, and `trivy config` names the YAML file when it exists (`src/devops_cli/security/trivy.py:244-259`).
   The table keeps its shape of one row per file, so the reader, its signature and its parsers do not change.
2. **Add no row for `trivy` and no row for `.trivyignore`.**
   `trivy fs` reads `.trivyignore`, which this tree does not hold (`ls .trivyignore` reports no such file), and the reader parses the TOML and YAML forms only (`_read_ignore_file`, `src/devops_cli/security/ignore_expiry.py:195-201`).
   A row for either would name a source that the report cannot read or that no file fills.
3. **One row for the whole file keeps both YAML sections.**
   A full `devops scan report` runs `trivy-config`, so the daily routine "Ignore Entry Renewal" (`docs/ROUTINE_TASKS.md:46`) still lists the `vulnerabilities` entries of the image scan, which `trivy config` does not apply.
   The cost is that `--scanner trivy-config` lists those entries too; one file keeps one row, and the reader maps a file to a scanner and not a section to a scanner.
4. **Accept exit 1 from the `Security Scan` step when an entry of the file ends within 1 UTC day or has ended.**
   The step applies the file, so the report must enforce the renewal rule of `SECURITY.md:106` on it.
   The exit status is the contract of #8318 and #8699 for a report that runs the reader of the file, and AGENTS.md rule 5 forbids lowering it.
5. **Change the tests that name the reader, and add the tests of the issue.**
   In `tests/security/test_ignore_expiry.py`, 8 of the 9 tests pass `trivy` where they read `.trivyignore.yaml`: 5 `evaluate_ignore_expiry` calls name it (`tests/security/test_ignore_expiry.py:36,58,78,131,158`), the malformed-entry test names it in `_MALFORMED_TREE_SCANNERS` (`tests/security/test_ignore_expiry.py:17`), and 2 report tests run `--scanner trivy` (`tests/security/test_ignore_expiry.py:177,196`).
   Each takes `trivy-config` in place of `trivy`, because the probe of 2026-12-13 gives 0 entries and exit 0 for `trivy` and 1 entry and exit 1 for `trivy-config` on a tree with an entry that ends tomorrow.
   The test of the table pins the mapping that the issue names, and the 2 report tests of the issue cover the two scanners.
   In `tests/commands/test_scan.py`, the test of the `Security Scan` step's skip list (`tests/commands/test_scan.py:256-289`) expects exit 1 and the row, and the ended-entry test (`tests/commands/test_scan.py:292-312`) runs `--scanner trivy-config`, as the issue asks once #8699 has merged.
   The fixtures stay: `scanner_fake.script("trivy", ToolAnswer(stdout='{"Results": []}'))` answers both scanners, because both start the program `trivy` (`tests/support/fakes/scanners.py:228-235`).
6. **Keep the table in the reader's module, with a comment that names the reader.**
   Only `src/devops_cli/security/ignore_expiry.py` reads the table, so CONTRIBUTING.md ("Closed Lists and Standard Parsers") keeps it there and not in `config/constants.py`.
   The comment above it cites #8749 and #8989 and states that `trivy-config` reads `.trivyignore.yaml` and that `trivy fs` reads `.trivyignore` only.

## Rejected alternatives

- **Keep the row on `trivy`.** Rejected: `trivy fs` names no `--ignorefile` and reads `.trivyignore` by default (`trivy fs --help`, Trivy 0.77.0), so the report would list entries that no selected scanner applies and hide the entries that the `Security Scan` step applies. The probe of 2026-12-13 shows `trivy-config` lists 0 entries on a tree whose file holds one that ends tomorrow.
- **Map the file to both `trivy` and `trivy-config`.** Rejected: a row for `trivy` still names a file that `trivy fs` never reads, and its default scanners `vuln,secret` cannot apply a `misconfigurations` entry. The table would also list each entry twice in a report that runs both scanners.
- **Add a row for `.trivyignore` under `trivy`.** Rejected: the tree holds no `.trivyignore` (`ls .trivyignore` reports no such file), and `_read_ignore_file` parses the TOML and YAML forms only (`src/devops_cli/security/ignore_expiry.py:195-201`), so the row would read nothing.
- **Split the file by section, with `vulnerabilities` on another scanner.** Rejected: the image scan action is not a scanner of `devops scan report` (`.github/actions/image-scan/action.yml:31,57-60`), and the reader maps a file to a scanner (`src/devops_cli/security/ignore_expiry.py:186`), so a split would hide the `vulnerabilities` entries from a full report and from the daily renewal routine.
- **Add an option that turns off the expiry exit for the `Security Scan` step.** Rejected: the step applies the file through `trivy-config`, so such an option is an escape from a check of a file that the step applies, and `SECURITY.md:106` requires the renewal on or before the expiry day.
- **Keep `--scanner trivy` in the tests and read the file for both scanners.** Rejected: the tests would then assert a read that the `trivy fs` command does not make, which is the defect of the issue.

## Risks / Trade-offs

- A day on which an entry of `.trivyignore.yaml` ends within 1 UTC day fails the `Security Scan` step on each open pull request until the renewal merges. → The file holds 4 entries that end 2027-03-12, the renewal rule of `SECURITY.md:106` names the day, and #8699 makes an ended entry fail the step too, so the renewal must land on or before the expiry day.
- `--scanner trivy-config` lists the `vulnerabilities` entries of the image scan, which `trivy config` does not apply. → One file keeps one row, and a full report lists those entries for the daily renewal routine (`docs/ROUTINE_TASKS.md:46`).
- A report of `--scanner trivy` no longer lists `.trivyignore.yaml`. → `trivy fs` never applied that file, so the report loses no entry that the scanner applies.
- If a later Trivy release reads the YAML form under `trivy fs`, the table needs a second row. → `trivy fs --help` of the pinned tool shows the plain-text default, and the comment above the table names the reader of each form.
- A person who reads the table as a list of readers may add a row for a scanner that applies a file without reading it. → The comment above the table names the reader of each form, and the tests of the two scanners fail if the mapping flips back.

## Open Questions

None.
