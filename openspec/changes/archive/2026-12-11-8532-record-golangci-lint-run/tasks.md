## Tasks

- [x] 1.1 Record `golangci-lint` 2.16.0 findings run over `tests/fixtures/scanner_runs/trees/golangci-lint/` and add it to `tests/fixtures/scanner_runs/runs_with_findings.json` without changing existing entries.
- [x] 1.2 Add `test_golangci_lint_scanner_reads_recorded_run_with_findings` in `tests/security/test_golangci_lint_scanner.py`.
- [x] 1.3 Update `tests/support/fakes/scanners.py` docstring and `openspec/specs/scanner-recording/spec.md`.
- [x] 1.4 Verify `pytest tests/security/test_scanner_contract.py tests/security/test_golangci_lint_scanner.py`, `ruff check`, and `devops openspec archive`.
