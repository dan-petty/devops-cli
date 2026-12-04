## MODIFIED Requirements

### Requirement: Scan command uses v2 flags
`GolangciLintScanner.build_command` SHALL pass `--output.sarif.path=stdout` and `--show-stats=false` for every scan, so that stdout holds only the SARIF document. It SHALL pass `--default=none` before the `--enable` of each named linter, and MUST NOT pass `--out-format` or `--disable-all`.

#### Scenario: Default scan command
- **WHEN** `test_golangci_lint_build_command` calls `GolangciLintScanner().build_command(Path("."))`
- **THEN** the command holds `run`, `--output.sarif.path=stdout`, `--show-stats=false`, `--default=none`, and one `--enable` for each of `errcheck`, `govet`, and `staticcheck`, with neither `--out-format` nor `--disable-all`
