# Proposal: #8989

## Why

`devops scan report` lists the ignore entries that end soon, but it reads `.trivyignore.yaml` only when the report selects `trivy`, and `trivy fs` never reads that file (#8989).
The scanner that applies the file is `trivy-config`, so the report hides the entries that the `Security Scan` step of CI applies and lists entries that no selected scanner applies.

## What Changes

- `src/devops_cli/security/ignore_expiry.py` maps `.trivyignore.yaml` to `trivy-config` in `_IGNORE_FILE_SCANNERS`, in place of `trivy`, and holds no row for `trivy`.
  The `osv-scanner.toml` row and the `<name>-ignore.yaml` family stay, and the 3 UTC day listing, the 1 UTC day exit 1, the `Ignore entries ending soon` table and the `expiring_ignores` key do not change.
- `tests/security/test_ignore_expiry.py` gives each `evaluate_ignore_expiry` call and each `scan report` call that reads `.trivyignore.yaml` the scanner `trivy-config` in place of `trivy`, and gains one test of the table and two tests of the report of the issue.
- `tests/commands/test_scan.py` changes its `Security Scan` step test to expect exit 1 and the row of the entry, and its ended-entry test runs `--scanner trivy-config` in place of `--scanner trivy`.
- `SECURITY.md:106` names `trivy-config` as the reader of `.trivyignore.yaml`.
- No option, help text, message, JSON key, SARIF field, workflow or manifest changes.
  The `Security Scan` step of `.github/workflows/ci.yml:125-127` keeps its command and starts to list the entries of `.trivyignore.yaml` and to exit 1 when one ends within 1 UTC day or has ended.

This change carries a spec delta because the output and the exit status of `devops scan report` are behavior that a consumer observes.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `security-scan-surface`: "The row reads all ignore sources" names `trivy-config` as the reader of `.trivyignore.yaml` and gains the two report scenarios of the issue; "Exit 1 for an entry that ends within 1 day" and "Ended entry is listed with a failing status" take the scanner set `trivy-config` in place of `trivy` in their scenario.

## Impact

- `src/devops_cli/security/ignore_expiry.py`: one row of one table and its comment. No function signature, message or window changes.
- `tests/security/test_ignore_expiry.py`: 8 of its 9 tests change the scanner that reads `.trivyignore.yaml`, and 3 tests are added.
  `tests/commands/test_scan.py`: 2 of its 15 tests change, and no test is added.
- `SECURITY.md:106`: one file name in the Renewal paragraph.
- `openspec/specs/security-scan-surface/spec.md`: 3 requirements change through the delta of this change.
- No setting, dependency, manifest, workflow, model prompt or generated document changes. `devops review`, `devops scan trivy` and `devops scan trivy --type config` do not change.
- The 41 open Trivy-config alerts stay with #8954, and this change touches no entry of `.trivyignore.yaml`.

## Feasibility

- The premise holds on this tree. `trivy fs` reads no `.trivyignore.yaml`:
  - `trivy fs --help` of the installed Trivy 0.77.0 (`/usr/local/bin/trivy`) prints `--ignorefile string  specify .trivyignore file (empty string disables loading) (default ".trivyignore")`, so the file that `trivy fs` reads is the plain-text `.trivyignore` of its working directory.
  - The same help prints `--scanners strings ... (default [vuln,secret])`, so `trivy fs` runs no `misconfig` scanner.
  - `uv run devops scan report --dry-run --json` on a temporary tree holding `.trivyignore.yaml` gives the argv `trivy fs <tree> --severity UNKNOWN,LOW,MEDIUM,HIGH,CRITICAL --format json --quiet` and `trivy config <tree> ... --skip-dirs ...`, and neither names `--ignorefile`. The dry-run plan builds each command with no `cwd`, so it shows the `--ignorefile` of a real `trivy config` run nowhere; the test of the next bullet holds that argument.
  - `TrivyConfigScanner.build_command` adds `--ignorefile <cwd>/.trivyignore.yaml` when that file exists (`src/devops_cli/security/trivy.py:244-259`), and `tests/security/test_trivy_config_ignore.py:15-27` holds that behavior.
- The reader hides the entries from `trivy-config` today. A probe of 2026-12-13 on a temporary tree whose `.trivyignore.yaml` holds one entry that ends tomorrow: `evaluate_ignore_expiry(tree, scanners={'trivy'})` gives 1 entry and exit 1, and `evaluate_ignore_expiry(tree, scanners={'trivy-config'})` gives 0 entries and exit 0.
- A probe of 2026-12-13 with the table of this change patched in memory, through `CliRunner` and the `scanner_fake` fixture: `scan report --scanner trivy-config <tree>` exits 1 and renders `Ignore entries ending soon` with `KSV-9999`, its end date and `#9001`; `scan report --scanner trivy <tree>` exits 0 and renders no table; `scan report --skip bandit,trivy,kubelinter,kubeconform <tree>` exits 1 and renders that row. So each scenario of the issue is reachable with the fixtures that the two test files already use.
- The `Security Scan` step passes on the day of the merge: `.trivyignore.yaml` holds 4 entries, each with `expired_at: 2027-03-12`, and `evaluate_ignore_expiry(Path('.').resolve(), scanners=<the 13 registered scanners>)` gives 0 entries and exit 0. So no entry ends within 3 UTC days, and the step exits 0.
- The table holds 2 rows today: `(".trivyignore.yaml", "trivy")` and `("osv-scanner.toml", "osv-scanner")` (`src/devops_cli/security/ignore_expiry.py:21-24`). The registry holds 13 scanners (`global_scanner_registry.list_scanners()`), and `trivy-config` is one of them (`src/devops_cli/security/registry.py:44`). So one row changes, and the row that changes names a registered scanner.
- Two claims of the issue body are stale on this tree, and neither weakens the premise:
  - The body says "the repository has no `trivy.yaml`". The tree holds `trivy.yaml`, and it sets only `rego.data: [.trivy/data]` for the Rego checks of `trivy config`; it names no `ignorefile`. The `trivy fs` command still reads `.trivyignore` only.
  - The body says the tree holds 9 ended entries, and its Dependencies section asks to merge after #8954 renews or removes them. The tree holds 4 entries, each renewed to 2027-03-12 by the owner decision of 2026-12-12 on #9386, and #8954 stays open for the 41 alerts. So the part of #8954 that this change needs is already on `main`, and this change does not wait for it.
- #8699 has merged: `IgnoreExpiryReport.exit_code` is 1 for an ended entry (`src/devops_cli/security/ignore_expiry.py:70-73`), and its test `test_scan_report_trivy_exits_1_and_bandit_exits_0_on_ended_entry` is at `tests/commands/test_scan.py:292-312`. The issue asks that test to move to `--scanner trivy-config` in this pull request, and this change does that.
- The line numbers of the body have drifted, and each path of the body still exists: the table is at `src/devops_cli/security/ignore_expiry.py:19-24` as the body says, the fact about `--ignorefile` is at `src/devops_cli/config/constants.py:5772-5774` where the body gives 5647, the `Security Scan` step is at `.github/workflows/ci.yml:125-127` where the body gives 122, the requirement "The row reads all ignore sources" is at `openspec/specs/security-scan-surface/spec.md:65-78` where the body gives 72-85, and `SECURITY.md:106` holds the Renewal sentence as the body says.
- Not confirmed: a CI run of the pull request, the effect on an open pull request on a day when an entry ends, and the reading of `expired_at` by a live `trivy config` run.

## Existing Tool Considered

The alternatives check of 2026-12-12 in the body of the issue gives the verdict `none`: its 10 searches and its 5 results per search found no open, maintained tool or library that warns before an ignore entry ends.
Trivy itself applies `expired_at` at scan time and warns nobody, which the same check records.
So the change builds no tool and adds no dependency; it corrects one table row of the reader that #8318 built.
The written cost of the change is about 20,000 tokens and 45 minutes to build, and no cost to keep beyond the tests, as the body states.
The change deletes no internal code: it changes one row of `_IGNORE_FILE_SCANNERS`, the comment above it, the tests that read the table, and one sentence of `SECURITY.md`.
