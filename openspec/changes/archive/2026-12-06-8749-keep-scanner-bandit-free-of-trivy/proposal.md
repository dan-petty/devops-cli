# Proposal: #8749

## Why

`devops scan report` evaluates every scanner ignore file of the tree whatever scanner it runs, so an entry of `.trivyignore.yaml` that ends within 1 UTC day makes the command exit 1 also under `--scanner bandit` and under `--skip bandit,trivy,kubelinter,kubeconform` (#8749).
On 2026-12-06 three entries of `#3908` end 2026-12-07 and are urgent, so `test_the_scan_report_runs_bandit_on_this_repository_with_the_gate_s_config` fails with exit 1 and 0 Bandit findings, and the `Static Analysis` job of `.github/workflows/ci.yml` fails on each open pull request.

## What Changes

- `src/devops_cli/security/ignore_expiry.py` gains one module-level table that names the scanner of each ignore file: `.trivyignore.yaml` for `trivy`, `osv-scanner.toml` for `osv-scanner`, and `<name>-ignore.yaml` for the scanner `<name>`.
  `collect_expiring_ignores` and `evaluate_ignore_expiry` take the set of scanners that run as a required keyword `scanners`, and read the ignore file of a scanner in that set only.
  The 3 UTC day listing, the 1 UTC day exit 1, the `Ignore entries ending soon` table and the `expiring_ignores` key of the serialized output do not change.
- `src/devops_cli/commands/scan.py:881` passes the set that `_resolve_selected_scanners` already returns (`selected`) to `evaluate_ignore_expiry`.
  `--scanner` and `--skip` still cannot combine (`src/devops_cli/commands/scan.py:784-786`), and that set is exactly the scanners that run.
- `tests/security/test_ignore_expiry.py` gives each `evaluate_ignore_expiry` call the set of scanners whose ignore files the test writes, and its two report tests that read `.trivyignore.yaml` under `--scanner bandit` change to `--scanner trivy`, a scanner that reads that file.
- `tests/commands/test_scan.py` gains the two report tests of the issue, through the shared `cli` fixture: `--scanner bandit` on a tree whose `.trivyignore.yaml` and `osv-scanner.toml` each hold an entry that ends within 1 UTC day, and `--skip bandit,trivy,kubelinter,kubeconform` on a tree whose `.trivyignore.yaml` does; each exits 0.
- `SECURITY.md:106` states that `devops scan report` reads the ignore file of each scanner that runs.
- `.github/workflows/ci.yml` does not change: its command already skips `trivy`, and the step exits 0 once the expiry check follows the scanners that run.

This change carries a spec delta because the exit status and the output of `devops scan report` are behavior that a consumer observes.
The 1 UTC day window and the exit 1 stay, so the change lowers no threshold of AGENTS.md rule 5.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `security-scan-surface`: the requirement "Exit 1 for an entry that ends within 1 day" takes an entry of a scanner in the set that the report runs, and the requirement "The row reads all ignore sources" names the scanner of each ignore file and reads no ignore file of a scanner that does not run.

## Impact

- `src/devops_cli/security/ignore_expiry.py`: one table, one filtered read, and the `scanners` keyword of two functions. The unconditional read of the three ignore sources goes.
- `src/devops_cli/commands/scan.py`: one call at line 881. No option, help text or message changes.
- `tests/security/test_ignore_expiry.py`: each of its 9 calls to `evaluate_ignore_expiry` gains the set, and its two report tests that read `.trivyignore.yaml` under `--scanner bandit` change to `--scanner trivy`. `tests/commands/test_scan.py` gains the 2 report tests of the issue. `tests/commands/test_security_bandit.py` does not change and starts to pass.
- `SECURITY.md:106`: one parenthetical of the Renewal paragraph.
- No setting, dependency, manifest, model prompt, SARIF field or JSON key changes. `devops review` reads no ignore file and does not change.
- The renewal of the `#3908` entries stays with #3908, and the `Static Analysis` job passes before it.

## Feasibility

- `src/devops_cli/commands/scan.py:881` calls `evaluate_ignore_expiry(target_abs)` with no scanner set, and `src/devops_cli/security/ignore_expiry.py:176-207` reads `.trivyignore.yaml`, each `*-ignore.yaml` file and `osv-scanner.toml` of the tree whatever the set. The premise of the issue holds on this tree.
- A probe of 2026-12-06 with `uv run python` on this checkout: `evaluate_ignore_expiry(Path('.').resolve())` returns 12 entries and exit status 1. Three of them end 2026-12-07 with `days_left` 1 (`KSV-0020`, `KSV-0021`, `KSV-0125`, issue `#3908`, source `.trivyignore.yaml`), and the other 9 ended 2026-12-01 to 2026-12-03.
- `uv run pytest -n 0 tests/commands/test_security_bandit.py` of 2026-12-06 gives 1 failed and 12 passed: `test_the_scan_report_runs_bandit_on_this_repository_with_the_gate_s_config` asserts exit 0 and gets 1 (`tests/commands/test_security_bandit.py:249`).
- The set of scanners that the guard reads is the 13 names of `global_scanner_registry.list_scanners()`: `bandit`, `gitleaks`, `golangci-lint`, `kubeconform`, `kubelinter`, `osv-scanner`, `pluto`, `polaris`, `semgrep`, `tflint`, `trivy`, `trivy-config`, `zizmor`. Two of them own an ignore file in this tree: `trivy` reads `.trivyignore.yaml` and `osv-scanner` reads `osv-scanner.toml`. The other 11 own no ignore file of the three kinds and the guard leaves each of them as it is. The tree holds no `*-ignore.yaml` file (`Path('.').glob('*-ignore.yaml')` is empty), and `Path('.trivyignore.yaml').name.endswith('-ignore.yaml')` is `False`, so the `*-ignore.yaml` branch never reads `.trivyignore.yaml`.
- `_resolve_selected_scanners` (`src/devops_cli/commands/scan.py:775-802`) returns the `--scanner` names, or every registered name minus the `--skip` names, and refuses both options together. So the command already holds the set to pass, and no new option is needed.
- A probe of `report --scanner trivy` through `CliRunner` with the `scanner_fake` fixture, on a temporary tree whose `.trivyignore.yaml` holds one entry ending today, runs `trivy fs`, renders `Ignore entries ending soon` and exits 1. So the two report tests that need a scanner which reads `.trivyignore.yaml` can use `--scanner trivy` with the clean answer `ToolAnswer(stdout='{"Results": []}')`.
- A probe of `scan report --sarif <path> --skip bandit,trivy,kubelinter,kubeconform` through the shared `cli` fixture with the `scanner_fake` fixture, on a temporary tree whose `.trivyignore.yaml` holds one entry ending today, runs gitleaks and semgrep, reports `pluto`, `tflint` and `trivy-config` as not on `PATH`, renders the table and exits 1. So the second report test of the issue needs those two fixtures and no other stand-in.
- `uv run devops docs generate` on this tree writes no change (`git status --short` is empty after it), so the generated reference stays as it is.
- Not confirmed: a CI run of the pull request, the effect on an open pull request, and the renewal of the `#3908` entries.

## Existing Tool Considered

The alternatives check of 2026-12-06 in the body of the issue gave the verdict `none`, and its seven searches found no open, maintained tool or library that scopes an ignore-file expiry check to the scanners that run. The need is one filter in this project's own reader, so the change builds no tool and adds no dependency.
The written cost is about 30 lines of code and 4 tests: about 6,000 tokens to build, about 2,000 tokens a year to keep and fix, and about 1 hour elapsed.
The change deletes the unconditional read of the three ignore sources at `src/devops_cli/security/ignore_expiry.py:186-199` and the guard `path != trivy_file` at line 191, and replaces them with the table-driven read.
