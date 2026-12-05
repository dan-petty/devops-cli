# ci-image-scan Specification

## Purpose
How CI scans each container image for vulnerabilities: one composite action runs the pinned Trivy image, records SARIF in code scanning and prints the findings in the log, and `.trivyignore.yaml` holds each image finding that no release fixes yet, scoped to one binary.

## Requirements

### Requirement: One action scans an image
`.github/actions/image-scan` SHALL run the Trivy image, pinned by tag and digest, on its `image-ref` with `--scanners vuln --severity HIGH,CRITICAL --ignore-unfixed`, its `ignore-file` (default `.trivyignore.yaml`) and its `exit-code` (default 1). It SHALL accept `upload-sarif` (default true) and upload the SARIF with `upload-sarif` under its `category` only when `upload-sarif` is true.

#### Scenario: The action is validated
- **WHEN** a developer runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** the command exits 0 and reports no finding in `.github/actions/image-scan/action.yml`

#### Scenario: A finding fails the scan and the log names it
- **WHEN** a job calls the action with exit code 1 on an image that holds a fixed HIGH finding that no entry of the ignore file matches
- **THEN** the step fails, the job log shows the finding in a table, and code scanning lists an analysis of the category of the caller

#### Scenario: SARIF upload is disabled
- **WHEN** a job calls the action with `upload-sarif: "false"`
- **THEN** the scan generates the SARIF file and prints findings, but skips the upload step

### Requirement: The image jobs scan with the action
The image jobs of `ci.yml`, the `Verify` job of `release-image.yml`, the `devcontainer-smoke` job of `publish.yml`, and `devcontainer-image.yml` SHALL call `.github/actions/image-scan`. The Service and MCP Server build scans SHALL use exit code 1. The Runner, DevContainer, and daily rescan runs SHALL use exit code 0.

#### Scenario: The image workflows are validated
- **WHEN** a developer runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** the command exits 0 and reports no finding in the image workflows

#### Scenario: Code scanning holds each image
- **WHEN** a person runs `uv run devops gh api 'repos/dan-petty/devops-cli/code-scanning/analyses?per_page=100' --jq '[.[].category] | unique'` after the merge
- **THEN** the list holds `trivy-image-service`, `trivy-image-runner` and `trivy-image-mcp-server`

#### Scenario: A finding in the runner image reports and stops no build
- **WHEN** the Runner Image job scans a runner image whose devtools tool binaries hold a fixed HIGH finding
- **THEN** the scan step exits 0, the job log shows the finding in a table, and code scanning lists the finding under `trivy-image-runner`

### Requirement: An image entry names one finding in one binary
Each entry of `vulnerabilities:` in `.trivyignore.yaml` SHALL name one finding `id`, the Trivy target of one binary in `paths`, the package that Trivy reports in `purls`, a `statement` that names the tracking issue, and an `expired_at` date. The repository SHALL hold no other ignore file for an image scan.

#### Scenario: An entry hides the finding only in its binary
- **WHEN** a developer runs `trivy image --ignorefile .trivyignore.yaml --show-suppressed --format json` on the built MCP server image, then changes the `paths` of one entry and runs it again
- **THEN** each suppressed finding names only the binary of its entry, and the second run reports the finding of the changed entry

#### Scenario: The legacy ignore files are absent
- **WHEN** a developer runs `git ls-files .trivyignore .trivyignore-mcp-server .trivyignore-tofu`
- **THEN** the command prints no path and exits 0

### Requirement: Daily rescan of published images
The workflow `.github/workflows/image-rescan.yml` SHALL run daily at 04:45 UTC on a matrix across each image that `publish.yml` publishes: `service`, `runner`, `mcp-server`, `uv-seed` and `devcontainer`. It SHALL scan each image from `ghcr.io` with exit code 0 and upload SARIF under category `trivy-image-<name>`.

#### Scenario: Rescan workflow lint
- **WHEN** a developer runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** the command exits 0 and reports no finding for `.github/workflows/image-rescan.yml`

#### Scenario: The rescan covers the uv seed image
- **WHEN** a person runs the `Image Rescan` workflow by hand on `main`
- **THEN** the job `Rescan Image (uv-seed)` succeeds, and code scanning holds an analysis of the category `trivy-image-uv-seed`

### Requirement: The scans of the Runner Image job run at the same time
The `Runner Image` job of `ci.yml` SHALL run each image scan as a background step and SHALL wait for all of them before it ends, so a failed gate scan fails the job. `.github/actions/image-scan` SHALL give each `category` its own Trivy cache directory.

#### Scenario: The scans overlap and pass
- **WHEN** a person reads the `Runner Image` job of a pull request that changes image content
- **THEN** the scans start before the earlier scans end, no log holds a cache lock error, and each category uploads its SARIF
