# Tasks

## 1. The expiry check follows the scanners that run

Kind: behavior. Reads: `src/devops_cli/security/ignore_expiry.py`, `src/devops_cli/commands/scan.py`, `tests/security/test_ignore_expiry.py`, `tests/commands/test_scan.py`, `tests/commands/test_security_bandit.py`. Changes: `src/devops_cli/security/ignore_expiry.py`, `src/devops_cli/commands/scan.py`, `tests/security/test_ignore_expiry.py`, `tests/commands/test_scan.py`.

- [x] 1.1 In `tests/security/test_ignore_expiry.py`, give each call to `evaluate_ignore_expiry` the set of scanners whose ignore files the test writes: `{"trivy"}` for a test that writes `.trivyignore.yaml`, `{"osv-scanner"}` for `osv-scanner.toml`, and `{"secrets"}` for `secrets-ignore.yaml`, and the union of them for a test that writes several. Change the two report tests at lines 162 and 183 to `--scanner trivy` with `scanner_fake.script("trivy", ToolAnswer(stdout='{"Results": []}'))`, a scanner that reads `.trivyignore.yaml`. Each test of this file fails on this tree, for the unknown keyword or for the new assertion, and the suite outside this file passes.
  - Verification: `$ uv run pytest -n 0 tests/security/test_ignore_expiry.py`
- [x] 1.2 Add the two report tests of the issue to `tests/commands/test_scan.py`, invoked through the shared `cli` fixture with the `scanner_fake` and `cached_default_ruleset` fixtures that the other report tests of the file use. The first runs `scan report --scanner bandit` on a tree whose `.trivyignore.yaml` and `osv-scanner.toml` each hold an entry that ends tomorrow, and the second runs `scan report --sarif <path> --skip bandit,trivy,kubelinter,kubeconform` on a tree whose `.trivyignore.yaml` holds an entry that ends tomorrow, the skip list of the `Security Scan` step (`.github/workflows/ci.yml:122`). Each asserts exit status 0, and the first asserts that the output holds no `Ignore entries ending soon` table and no finding ID of either file. Both fail on this tree with exit status 1.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_scan.py`
- [x] 1.3 Add the table `_IGNORE_FILE_SCANNERS` to `src/devops_cli/security/ignore_expiry.py` with the rows `(".trivyignore.yaml", "trivy")` and `("osv-scanner.toml", "osv-scanner")`, take the scanner of each `<name>-ignore.yaml` from its name, and pick the parser by the file's suffix with a `match`. Take the set of scanners that run as a required keyword `scanners` in `collect_expiring_ignores` and `evaluate_ignore_expiry`, and read the ignore file of a scanner in that set only. Delete the guard `path != trivy_file` at line 191. Pass `selected` at `src/devops_cli/commands/scan.py:881`, keep the expiry exit after `_enforce_gate` (`src/devops_cli/commands/scan.py:898-905`), and change no option, help text or message.
  - Verification: `$ uv run pytest -n 0 tests/security/test_ignore_expiry.py tests/commands/test_scan.py tests/commands/test_security_bandit.py`
- [x] 1.4 Prove the bandit gate test on this repository, whose `.trivyignore.yaml` holds the three `#3908` entries that end 2026-12-07, with that file unchanged. This test is the one that the `Tests & Coverage` and `Service Image Tests` shards run.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_security_bandit.py -k test_the_scan_report_runs_bandit_on_this_repository_with_the_gate_s_config`

## 2. Documents

Kind: other. Reads: `SECURITY.md`. Changes: `SECURITY.md`.

- [x] 2.1 In the Renewal paragraph of `SECURITY.md:106`, state that `devops scan report` reads the ignore file of each scanner that runs, with `.trivyignore.yaml` for `trivy` and `osv-scanner.toml` for `osv-scanner` in place of the list of three file names. Keep the command line, the 3-day renewal and the 14-day limit.
  - Verification: `$ uv run devops docs check && git grep -q -F "the ignore file of each scanner that runs" SECURITY.md`
- [x] 2.2 Regenerate the CLI reference and the generated documents. No option, help text or message changes, so the command writes no file.
  - Verification: `$ uv run devops docs generate && git diff --exit-code`

## 3. The gate of the repository

Kind: other. Reads: `CONTRIBUTING.md`. Changes: none.

- [x] 3.1 Run the hooks of the repository over every file and correct each finding.
  - Verification: `$ make lint`
- [x] 3.2 Run the test suite with the coverage floor of the tree.
  - Verification: `$ make test`

## Workflow follow-up

- The renewal of the three `#3908` entries of `.trivyignore.yaml` (`expired_at: 2026-12-07`) stays with #3908; this change makes each report independent of their dates.
- Pending an agent: after the merge, run `uv run pytest -n 0 tests/commands/test_security_bandit.py -k test_the_scan_report_runs_bandit_on_this_repository_with_the_gate_s_config` on `main` and post its exit status and its test count in one comment on #8749; it exits 0 while `.trivyignore.yaml` still holds an entry that ends within 1 UTC day.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
