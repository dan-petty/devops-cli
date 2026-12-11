## Why

`tests/fixtures/scanner_runs/runs_with_findings.json` held no recorded `golangci-lint` run with findings because the earlier recording host lacked the Go toolchain. With `go1.27.5` and `golangci-lint 2.16.0` now installed via the pinned devtools image (`dan-petty/devtools#256`), we can record the real SARIF 2.1.0 output so `ScannerFake` answers `golangci-lint` with a recorded run and `test_each_recorded_scanner_output_is_one_json_document` covers it.

## What Changes

- Record the `golangci-lint` 2.16.0 findings run over `tests/fixtures/scanner_runs/trees/golangci-lint/` using the existing recorder (`tests/support/scanner_recording.py`) and add only the `golangci-lint` entry to `tests/fixtures/scanner_runs/runs_with_findings.json`.
- Add `test_golangci_lint_scanner_reads_recorded_run_with_findings` in `tests/security/test_golangci_lint_scanner.py` exercising `ScannerFake.script_run_with_findings("golangci-lint")`.
- Update the docstring of `tests/support/fakes/scanners.py` and `openspec/specs/scanner-recording/spec.md` to document the recorded `golangci-lint` run.

## Capabilities

### Modified Capabilities

- `scanner-recording`: Update the recorded JSON scanner findings requirement to include `golangci-lint` alongside Trivy, zizmor, kube-linter, and Ruff.

## Impact

- `tests/fixtures/scanner_runs/runs_with_findings.json`
- `tests/security/test_golangci_lint_scanner.py`
- `tests/support/fakes/scanners.py`
- `openspec/specs/scanner-recording/spec.md`

## Premise Check

Verified locally before recording:
- `go version` is `go1.27.5 linux/amd64` and `golangci-lint --version` is `2.16.0`.
- `_record_findings_entry("golangci-lint", ...)` exits `1` and writes one SARIF 2.1.0 JSON document on stdout containing one `govet` result at `main.go:6`.

## Existing Tool Considered

Uses the existing opt-in scanner recorder in `tests/support/scanner_recording.py` and the installed `golangci-lint` 2.x + `go` binaries from the pinned devtools image. No new tool or hand-written SARIF fixture is added.
