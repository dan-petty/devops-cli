# Spec Delta

## MODIFIED Requirements

### Requirement: The image jobs scan each image
The image jobs of `image.yml` (the `service-image` job via the reusable workflow of `dan-petty/github-workflows`; the `runner-image` job via `.github/actions/image-scan`), `Verify` of `release-image.yml`, `devcontainer-smoke` of `publish.yml`, `devcontainer-image.yml`, and `image-scan-pr.yml` scan job SHALL scan each image with Trivy and upload SARIF. Service and MCP Server build scans SHALL use exit code 1; Runner, DevContainer, weekly rescan and pull request scans SHALL use exit code 0.

#### Scenario: The image workflows are validated
- **WHEN** a developer runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** the command exits 0 and reports no finding in the image workflows

#### Scenario: Code scanning holds each image
- **WHEN** a person runs `uv run devops gh api --paginate 'repos/dan-petty/devops-cli/code-scanning/analyses?ref=refs/heads/main&tool_name=Trivy&per_page=100' --jq '.[].category' | sort -u`
- **THEN** the list holds `trivy-image-devcontainer`, `trivy-image-mcp-server`, `trivy-image-runner` and `trivy-image-service`, and no other category, because `sort -u` lists each distinct category once across all pages

#### Scenario: A finding in the runner image reports and stops no build
- **WHEN** the Runner Image job scans a runner image whose devtools tool binaries hold a fixed HIGH finding
- **THEN** the scan step exits 0, the job log shows the finding in a table, and code scanning lists the finding under `trivy-image-runner`

### Requirement: The scans of the Runner Image job run at the same time
The `Runner Image` job of `image.yml` SHALL run each image scan as a background step and SHALL wait for all of them before it ends, so a failed gate scan fails the job. `.github/actions/image-scan` SHALL give each `category` its own Trivy cache directory.

#### Scenario: The scans overlap and pass
- **WHEN** a person reads the `Runner Image` job of a pull request that changes image content
- **THEN** the scans start before the earlier scans end, no log holds a cache lock error, and each category uploads its SARIF

### Requirement: A HIGH finding is reported and does not fail the gate
A fixed HIGH finding SHALL stay in the SARIF and in the table of the job log, and SHALL NOT fail a step of the action or a job of `image.yml`. The `service-image` job of `image.yml` SHALL pass `gate-severity: CRITICAL` to the reusable image workflow, and the `runner-image` job SHALL pass exit code 1 to the `mcp-server` scan and exit code 0 to the `runner` scan of `.github/actions/image-scan`.

#### Scenario: A HIGH finding in an image of a pull request
- **WHEN** the `Service Image` job of `image.yml` scans an image that holds a fixed HIGH finding and no fixed CRITICAL finding
- **THEN** the job passes, its log shows the HIGH finding in a table, and code scanning lists the finding under `trivy-image-service`

#### Scenario: A HIGH finding in the Runner Image job
- **WHEN** the `Runner Image` job of `image.yml` scans an image that holds a fixed HIGH finding and no fixed CRITICAL finding
- **THEN** the job passes, its log shows the HIGH finding in a table, and code scanning lists the finding under the category of the target

#### Scenario: A HIGH finding with no CRITICAL finding
- **WHEN** a job calls the action with exit code 1 on an image that holds a fixed HIGH finding and no fixed CRITICAL finding
- **THEN** every step of the action passes, the job log shows the HIGH finding in a table, and the SARIF that code scanning records holds it
