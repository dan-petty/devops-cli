## ADDED Requirements

### Requirement: Ruff and golangci-lint read SARIF through the one reader
`RuffScanner.parse_output` and `GolangciLintScanner.parse_output` SHALL read their SARIF output through `findings_from_sarif`, which reads the document with `from_sarif`.

#### Scenario: golangci-lint names a file with a percent escape
- **WHEN** `GolangciLintScanner.parse_output` reads a SARIF result at `pkg/a%40b.go`, line 6
- **THEN** the finding has the location `pkg/a@b.go:6`

### Requirement: A Ruff finding names its file relative to the scanned tree
`RuffScanner` SHALL keep the tree that its scan gets, and SHALL make the decoded path of each finding relative to that tree.

#### Scenario: A Ruff result names a file in the tree
- **WHEN** Ruff answers a scan of `<tree>/canary.py` with a result at the URI `file://<tree>/canary.py`, line 21
- **THEN** the scan has the status `ran` and one finding at `canary.py:21`

#### Scenario: A Ruff URI holds percent escapes
- **WHEN** Ruff answers with a result at the URI `file://<tree>/sub%40dir/b%2520.py`, line 21
- **THEN** the finding is at `sub@dir/b%20.py:21`

#### Scenario: The review admits the Ruff finding of a changed file
- **WHEN** a review of the changed file `canary.py` runs Ruff, and Ruff answers with a result at the URI `file://<tree>/canary.py`, line 21
- **THEN** the evidence of `canary.py` holds the Ruff finding at `canary.py:21`

### Requirement: The text of a Ruff finding comes from its result
The description of a Ruff finding SHALL be the message of its result. Its fix SHALL be the description of the first fix of the result, else `See <helpUri>` of its rule, else empty. Its references SHALL hold the `helpUri` of its rule. The scan SHALL NOT read the `help` or the `fullDescription` of a Ruff rule.

#### Scenario: A Ruff result has a message and a fix
- **WHEN** Ruff answers with a B006 result with the message `Do not use mutable data structures for argument defaults` and the fix `Replace with None; initialize within function`
- **THEN** the finding has that message as its description and that fix as its fix

#### Scenario: A Ruff result has no fix
- **WHEN** Ruff answers with a BLE001 result with no fix, whose rule has the help URI `https://docs.astral.sh/ruff/rules/blind-except`
- **THEN** the fix of the finding is `See https://docs.astral.sh/ruff/rules/blind-except`

### Requirement: Only an empty SARIF output is a clean scan
A Ruff or golangci-lint scan SHALL have the status `ran` with no findings when the output of the tool is empty. A scan whose output is not empty and is not a SARIF 2.1.0 object SHALL have the status `failed`, also when the tool exits 0.

#### Scenario: The tool answers an empty output
- **WHEN** the tool executor answers Ruff or golangci-lint with an empty output and the exit code 0
- **THEN** the scan has the status `ran` and no findings

#### Scenario: The tool answers a JSON list
- **WHEN** the tool executor answers Ruff or golangci-lint with the output `[]` and the exit code 0
- **THEN** the scan has the status `failed`, no findings and the reason `Scanner execution failed: SARIF document must be a JSON object`

#### Scenario: The tool answers a text line
- **WHEN** the tool executor answers Ruff or golangci-lint with a text line that is not JSON and the exit code 0
- **THEN** the scan has the status `failed` and no findings

### Requirement: The scanner base reads one JSON document
`BaseSecurityScanner` SHALL parse the output of a tool with one `json.loads`. Output that is not one JSON document SHALL go to `parse_output` as text.

#### Scenario: A recorded scanner run
- **WHEN** a test parses the output of each recorded scanner run
- **THEN** each output parses with one `json.loads`
