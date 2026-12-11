## MODIFIED Requirements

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
