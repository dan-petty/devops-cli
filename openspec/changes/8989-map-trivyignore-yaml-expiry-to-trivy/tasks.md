# Tasks

## 1. The expiry check names the scanner that reads `.trivyignore.yaml`

Kind: behavior. Reads: `src/devops_cli/security/ignore_expiry.py`, `src/devops_cli/security/trivy.py`, `src/devops_cli/config/commands.py`, `tests/security/test_ignore_expiry.py`, `tests/commands/test_scan.py`. Changes: `src/devops_cli/security/ignore_expiry.py`, `tests/security/test_ignore_expiry.py`, `tests/commands/test_scan.py`.

- [ ] 1.1 In `tests/security/test_ignore_expiry.py`, give the scanner `trivy-config` in place of `trivy` to each of the 8 tests that read `.trivyignore.yaml`: the 5 `evaluate_ignore_expiry` calls at lines 36, 58, 78, 131 and 158 (`scanners={"trivy-config"}` and `scanners={"trivy-config", "osv-scanner"}`), the set `_MALFORMED_TREE_SCANNERS` at line 17 (`frozenset({"trivy-config", "osv-scanner", "str"})`), and the 2 report tests at lines 177 and 196 (`--scanner trivy-config`). Keep the answer `scanner_fake.script("trivy", ToolAnswer(stdout='{"Results": []}'))`, because both scanners start the program `trivy`. Each of the 8 tests fails on this tree with 0 entries, because the table names `trivy` today.
  - Verification: `$ uv run pytest -n 0 tests/security/test_ignore_expiry.py`
- [ ] 1.2 Add 3 tests to `tests/security/test_ignore_expiry.py`, after the tests of the report: `test_the_ignore_file_table_names_the_config_scan_for_the_trivy_yaml_file` asserts that the rows of `_IGNORE_FILE_SCANNERS` whose file is `.trivyignore.yaml` are exactly `(".trivyignore.yaml", "trivy-config")`; `test_scan_report_with_trivy_config_names_the_near_expiry_entry` runs `scan report --scanner trivy-config` through `CliRunner` with the `scanner_fake` fixture on a tree whose `.trivyignore.yaml` holds `KSV-9999` with `expired_at` 1 UTC day from today and `statement: Expiring tomorrow (#9001)`, and asserts exit status 1 and the output holds `KSV-9999`, the end date and `#9001`; `test_scan_report_with_trivy_names_no_near_expiry_trivy_yaml_entry` runs `scan report --scanner trivy` on the same tree and asserts exit status 0 and no `Ignore entries ending soon` table and no `KSV-9999` in the output. Each of the 3 tests fails on this tree, on the table row or on the assertion.
  - Verification: `$ uv run pytest -n 0 tests/security/test_ignore_expiry.py`
- [ ] 1.3 In `tests/commands/test_scan.py`, rename `test_the_security_scan_step_reads_no_near_expiry_trivy_entry` to `test_the_security_scan_step_reads_the_near_expiry_trivy_entry`, and assert exit status 1, the `Ignore entries ending soon` table, `KSV-9999`, its end date and the written SARIF file, with the skip list `bandit,trivy,kubelinter,kubeconform` unchanged. Rename `test_scan_report_trivy_exits_1_and_bandit_exits_0_on_ended_entry` to `test_scan_report_trivy_config_exits_1_and_bandit_exits_0_on_ended_entry`, run its first command with `--scanner trivy-config`, and keep the second with `--scanner bandit` at exit status 0. Correct the docstring of each test to the behavior that it asserts. Both tests fail on this tree.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_scan.py`
- [ ] 1.4 In `src/devops_cli/security/ignore_expiry.py`, change the row `(".trivyignore.yaml", "trivy")` of `_IGNORE_FILE_SCANNERS` to `(".trivyignore.yaml", "trivy-config")`, add no row for `trivy`, and state in the comment above the table that `trivy config` reads `.trivyignore.yaml` with `--ignorefile` and that `trivy fs` reads the plain-text `.trivyignore` only, citing #8749 and #8989. Change no function, signature, message, window or exit code.
  - Verification: `$ uv run pytest -n 0 tests/security/test_ignore_expiry.py tests/commands/test_scan.py`
- [ ] 1.5 Prove that the `Security Scan` step of the pull request passes: the reader over the 13 registered scanners of this tree prints the number of entries that end within 3 UTC days and the expiry exit, and the command exits 0 while no entry of `.trivyignore.yaml` ends within 1 UTC day or has ended. On the tree of this plan, whose 4 entries end 2027-03-12, it prints `0 0`.
  - Verification: `$ uv run python -c "import sys; from pathlib import Path; from devops_cli.security.ignore_expiry import evaluate_ignore_expiry as e; from devops_cli.security.registry import global_scanner_registry as g; r = e(Path('.').resolve(), scanners=set(g.list_scanners())); print(len(r.entries), r.exit_code); sys.exit(r.exit_code)"`

## 2. Documents

Kind: other. Reads: `SECURITY.md`, `docs/ROUTINE_TASKS.md`. Changes: `SECURITY.md`.

- [ ] 2.1 In the Renewal paragraph of `SECURITY.md:106`, name `trivy-config` in place of `trivy` as the reader of `.trivyignore.yaml`, and keep the command line, the `osv-scanner.toml` entry, the `<name>-ignore.yaml` family, the 1 UTC day exit and the 3-day renewal. `docs/ROUTINE_TASKS.md:46` names no scanner of a file, so it does not change.
  - Verification: `$ uv run devops docs check && ! git grep -n 'for .trivy.,' SECURITY.md && git grep -q -E 'for .trivy-config.,' SECURITY.md`
- [ ] 2.2 Regenerate the CLI reference and the generated documents. No command, option, help text or message changes, so the command writes no file.
  - Verification: `$ uv run devops docs generate && git diff --exit-code`

## 3. The gate of the repository

Kind: other. Reads: `CONTRIBUTING.md`. Changes: none.

- [ ] 3.1 Run the hooks of the repository over every file and correct each finding.
  - Verification: `$ make lint`
- [ ] 3.2 Run the test suite with the coverage floor of the tree.
  - Verification: `$ make test`
- [ ] 3.3 Validate the change and every spec with the strict rule of OpenSpec.
  - Verification: `$ uv run openspec validate --all --strict`

## Workflow follow-up

- The 41 open Trivy-config alerts and the judgment of each entry of `.trivyignore.yaml` stay with #8954; this change neither renews nor removes an entry.
- A row for the plain-text `.trivyignore` is not added, because `trivy fs` reads that file by default, this tree holds none, and the reader parses the TOML and YAML forms only.
- Pending an agent: after the merge, run `uv run devops scan report --scanner trivy-config` on `main` and post its exit status and the rows of `Ignore entries ending soon` in one comment on #8989; it lists the entries of `.trivyignore.yaml` and exits 0 while no entry ends within 1 UTC day.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
