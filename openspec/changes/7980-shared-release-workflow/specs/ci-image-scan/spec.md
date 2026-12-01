## MODIFIED Requirements

### Requirement: The image jobs scan with the action
The image jobs of `ci.yml`, the `Verify` job of `release-image.yml`, the `devcontainer-smoke` job of `publish.yml`, and `devcontainer-image.yml` SHALL call `.github/actions/image-scan`. The Service and MCP Server build scans SHALL use exit code 1. The Runner, DevContainer, and daily rescan runs SHALL use exit code 0.

#### Scenario: The image workflows are validated
- **WHEN** a developer runs `uv run devops ci --check --only actionlint,zizmor`
- **THEN** the command exits 0 and reports no finding in the image workflows

#### Scenario: Code scanning holds each image
- **WHEN** a person runs `uv run devops gh api 'repos/dan-petty/devops-cli/code-scanning/analyses?per_page=100' --jq '[.[].category] | unique'` after the merge
- **THEN** the list holds `trivy-image-service`, `trivy-image-runner` and `trivy-image-mcp-server`

#### Scenario: A finding in the runner image reports and stops no build
- **WHEN** the Runner Image job scans a runner image whose devtools tool binaries hold a fixed HIGH finding
- **THEN** the scan step exits 0, the job log shows the finding in a table, and code scanning lists the finding under `trivy-image-runner`

### Requirement: Daily rescan of published images
The workflow `.github/workflows/image-rescan.yml` SHALL run daily at 04:45 UTC on a matrix across each image that `publish.yml` publishes: `service`, `runner`, `mcp-server`, `uv-seed` and `devcontainer`. It SHALL scan each image from `ghcr.io` with exit code 0 and upload SARIF under category `trivy-image-<name>`.

#### Scenario: Rescan workflow lint
- **WHEN** a developer runs `uv run devops ci --check --only actionlint,zizmor`
- **THEN** the command exits 0 and reports no finding for `.github/workflows/image-rescan.yml`

#### Scenario: The rescan covers the uv seed image
- **WHEN** a person runs the `Image Rescan` workflow by hand on `main`
- **THEN** the job `Rescan Image (uv-seed)` succeeds, and code scanning holds an analysis of the category `trivy-image-uv-seed`
