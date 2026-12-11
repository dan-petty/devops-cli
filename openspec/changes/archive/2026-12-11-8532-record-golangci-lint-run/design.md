## Context

`tests/support/scanner_recording.py` already defines the `golangci-lint` command and committed fixture tree under `tests/fixtures/scanner_runs/trees/golangci-lint/`. Only the recorded output entry in `tests/fixtures/scanner_runs/runs_with_findings.json` was missing.

## Decisions

- Record only the `golangci-lint` findings entry via `tests.support.scanner_recording._record_findings_entry` and merge it into `runs_with_findings.json`, leaving every existing entry in `runs_with_findings.json` and `recorded_runs.json` untouched.
- Add a focused test in `tests/security/test_golangci_lint_scanner.py` proving `ScannerFake.script_run_with_findings("golangci-lint")` feeds the recorded SARIF run to `GolangciLintScanner` and yields the expected `main.go:6` finding.
