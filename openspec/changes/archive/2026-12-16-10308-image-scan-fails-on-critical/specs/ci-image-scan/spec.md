## MODIFIED Requirements

### Requirement: One action scans an image
`.github/actions/image-scan` SHALL run the Trivy image, pinned by tag and digest, on its `image-ref` with `--scanners vuln --severity HIGH,CRITICAL --ignore-unfixed` and its `ignore-file` (default `.trivyignore.yaml`), and write the SARIF with exit code 0. A last step SHALL run the gate with `--severity CRITICAL` and its `exit-code` (default 1). It SHALL accept `upload-sarif` (default true) and upload the SARIF under its `category` only when `upload-sarif` is true.

#### Scenario: The action is validated
- **WHEN** a developer runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** the command exits 0 and reports no finding in `.github/actions/image-scan/action.yml`

#### Scenario: A finding fails the scan and the log names it
- **WHEN** a job calls the action with exit code 1 on an image that holds a fixed CRITICAL finding that no entry of the ignore file matches
- **THEN** the step `Fail on a CRITICAL finding` fails, the job log shows the finding in a table, and code scanning lists an analysis of the category of the caller

#### Scenario: SARIF upload is disabled
- **WHEN** a job calls the action with `upload-sarif: "false"`
- **THEN** the scan generates the SARIF file and prints findings, but skips the upload step

## ADDED Requirements

### Requirement: A HIGH finding is reported and does not fail the gate
A fixed HIGH finding SHALL stay in the SARIF and in the table of the job log, and SHALL NOT fail a step of the action.

#### Scenario: A HIGH finding with no CRITICAL finding
- **WHEN** a job calls the action with exit code 1 on an image that holds a fixed HIGH finding and no fixed CRITICAL finding
- **THEN** every step of the action passes, the job log shows the HIGH finding in a table, and the SARIF that code scanning records holds it
