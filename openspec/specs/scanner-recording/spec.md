# scanner-recording Specification

## Purpose

Record scanner, Docker Engine, Valkey, and git contract fixtures inside isolated opt-in pytest runs using the `record` marker.

## Requirements

### Requirement: Opt-in record module
The test suite MUST provide `tests/security/test_scanner_record.py` marked with `record` and `live`, and default pytest runs SHALL deselect `record` tests.

#### Scenario: The record module is off by default
- **WHEN** pytest runs without `-m record`
- **THEN** `deselect_by_marker` deselects all `@pytest.mark.record` items and no fixture changes

### Requirement: Recorder runs in-process without python dash c
`tests/support/scanner_recording.py` and the four recorder docstrings SHALL use `uv run pytest -m record` and SHALL contain no `python -c` invocation.

#### Scenario: No recorder documents uv run python -c
- **WHEN** tests inspect `tests/support/fakes/scanners.py`, `docker_engine_recording.py`, `valkey_recording.py`, `git_recording.py`, and `test_scanner_record.py`
- **THEN** none contains `python -c` and each recorder docstring names `uv run pytest -m record`

### Requirement: Sanitized scanner fixture recording and committed trees
`record_scanner_fixtures` SHALL write `recorded_runs.json`, `runs_with_findings.json`, and `recorded_outputs.json` under its output directory, sanitize host paths to `{tree}` and `{workdir}`, and read findings inputs from `tests/fixtures/scanner_runs/trees/<tool>/`.

#### Scenario: Record route writes sanitized outputs
- **WHEN** `record_scanner_fixtures` runs against a `tmp_path` output directory with a stub `semgrep` on `PATH`
- **THEN** all three JSON files exist, the semgrep entry captures stub version and argv, and committed `recorded_runs.json` holds `{tree}/app.py` with no `/tmp/scanner-recording`

### Requirement: The recorder records a run with findings of each JSON scanner
`record_scanner_fixtures` SHALL record a run with findings of Trivy, zizmor, kube-linter, Ruff and golangci-lint with the command that each adapter makes, over the tree of the tool in `tests/fixtures/scanner_runs/trees/`. The recorder SHALL write the Python file of the Ruff run into the copied tree. It SHALL read the version of kube-linter with `kube-linter version` and of golangci-lint with `golangci-lint version --short`.

#### Scenario: The recorded runs of the JSON scanners
- **WHEN** a test reads `tests/fixtures/scanner_runs/runs_with_findings.json`
- **THEN** it holds a run of Trivy, zizmor, kube-linter, Ruff and golangci-lint, and each output parses with one `json.loads`

#### Scenario: The recorded Ruff run
- **WHEN** the scanner fake answers a Ruff scan of a tree with the recorded Ruff run
- **THEN** the scan gives F401 at `app.py:1` with the fix `Remove unused import: \`os\`` and BLE001 at `app.py:7` with the fix `See https://docs.astral.sh/ruff/rules/blind-except`

#### Scenario: The recorded golangci-lint run
- **WHEN** the scanner fake answers a golangci-lint scan of a Go module with the recorded golangci-lint run
- **THEN** the scan parses one SARIF 2.1.0 document and gives the recorded `govet` finding at `main.go:6`
