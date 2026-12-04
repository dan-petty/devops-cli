# review-golangci-lint Specification

## Purpose

Configure and run `golangci-lint` v2 flags and YAML configuration for Go static analysis in reviews.

## Requirements

### Requirement: Scan command uses v2 flags
`GolangciLintScanner.build_command` SHALL pass `--output.sarif.path=stdout` and `--show-stats=false` for every scan, so that stdout holds only the SARIF document. It SHALL pass `--default=none` before the `--enable` of each named linter, and MUST NOT pass `--out-format` or `--disable-all`.

#### Scenario: Default scan command
- **WHEN** `test_golangci_lint_build_command` calls `GolangciLintScanner().build_command(Path("."))`
- **THEN** the command holds `run`, `--output.sarif.path=stdout`, `--show-stats=false`, `--default=none`, and one `--enable` for each of `errcheck`, `govet`, and `staticcheck`, with neither `--out-format` nor `--disable-all`

### Requirement: Review config is v2 and accepted by golangci-lint
`CONST_REVIEW_SCAN_GOLANGCI_LINT_CONFIG` SHALL set `version: "2"`, `linters.default: none`, and `linters.settings.govet.enable: [lostcancel]`, with no `linters-settings`, `disable-all`, or `linters.enable` keys, and SHALL pass `golangci-lint config verify`.

#### Scenario: Review config passes schema and live verification
- **WHEN** `CONST_REVIEW_SCAN_GOLANGCI_LINT_CONFIG` is parsed as YAML and passed to `golangci-lint config verify -c`
- **THEN** YAML checks confirm v2 keys without v1 keys, `golangci-lint config verify` exits 0 with no output, and v2.15.0 SARIF parsing returns `Finding` objects

### Requirement: Canary registry and fixture cover golangci-lint v2
`CONST_CANARY_TOOLS` SHALL include `golangci-lint`, `CONST_CANARY_TOOL_TO_ANALYZER` SHALL map `golangci-lint` to `golangci-lint`, and `materialize_canary_fixtures` SHALL write `go.mod`, `canary.go`, and `.golangci.yml` (from `CONST_REVIEW_SCAN_GOLANGCI_LINT_CONFIG`) into `workdir`.

#### Scenario: Materialized Go canary fixture and tool list
- **WHEN** a test inspects `CONST_CANARY_TOOLS` and calls `materialize_canary_fixtures(tmp_path)`
- **THEN** `golangci-lint` is in `CONST_CANARY_TOOLS` and `go.mod`, `canary.go`, and `.golangci.yml` exist in `tmp_path`.

### Requirement: Build canary request for golangci-lint
`build_canary_request("golangci-lint", workdir)` SHALL return a `ToolRequest` targeting `canary.go` with v2 flags `--output.sarif.path=stdout`, `--show-stats=false`, `--config`, `.golangci.yml`, `--default=none`, `--enable`, `govet`, writable cache directories, and `GOPROXY=off` / `GOTOOLCHAIN=local` environment variables.

#### Scenario: Build request for golangci-lint
- **WHEN** a test calls `build_canary_request("golangci-lint", tmp_path)`
- **THEN** the returned `ToolRequest` has `tool == "golangci-lint"`, includes `--output.sarif.path=stdout`, `--show-stats=false`, and `canary.go`, sets `GOCACHE` and `GOLANGCI_LINT_CACHE` inside `writable_dirs`, and sets `GOPROXY=off` and `GOTOOLCHAIN=local`.

### Requirement: Canary gate validates recorded golangci-lint SARIF and rejects drift
`tests/fixtures/review_canary/recorded_outputs.json` SHALL hold the recorded `golangci-lint` `2.15.0` SARIF output, `evaluate_canary_gate("golangci-lint", recorded_output)` SHALL pass on the recorded output and fail on flag, config, or version drift that alters the output, and Go reviews SHALL run the `golangci-lint` canary before admitting findings.

#### Scenario: Recorded golangci-lint canary passes and drift fails
- **WHEN** a test runs `evaluate_canary_gate("golangci-lint", recorded_outputs["golangci-lint"]["output"])` and then runs it again with a changed rule, changed line, or empty results
- **THEN** the recorded output returns `passed=True` and `status="passed"`, and the drifted outputs return `passed=False` and `status="canary-failed"`.

#### Scenario: Failed golangci-lint canary withholds Go review findings
- **WHEN** a test runs `ReviewPipelineOrchestrator._run_static_scanners` on a Go file with `scanner_fake` whose `golangci-lint` canary returns drifted output
- **THEN** the orchestrator withholds the `golangci-lint` findings, records `canary-failed` in `rejection_counts`, and marks `static_analyzers["golangci-lint"]` as failed with reason `"canary failed"`.
