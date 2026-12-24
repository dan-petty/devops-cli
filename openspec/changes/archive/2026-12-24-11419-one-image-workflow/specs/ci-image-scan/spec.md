# ci-image-scan Specification

## MODIFIED Requirements

### Requirement: The image jobs scan each image
The image jobs `Service Image` and `Runner Image` of `image.yml` (via the reusable workflow of `dan-petty/github-workflows`), its scan job `DevContainer Image Scan`, the `Verify` job of `release-image.yml`, the `devcontainer-smoke` job of `publish.yml`, and `devcontainer-image.yml` SHALL scan each image with Trivy and upload SARIF. The Service and MCP Server build scans SHALL use exit code 1. The Runner, DevContainer and weekly rescan scans SHALL use exit code 0.

#### Scenario: The image workflows are validated
- **WHEN** a developer runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** the command exits 0 and reports no finding in the image workflows

#### Scenario: Code scanning holds each image
- **WHEN** a person runs `uv run devops gh api --paginate 'repos/dan-petty/devops-cli/code-scanning/analyses?ref=refs/heads/main&tool_name=Trivy&per_page=100' --jq '.[].category' | sort -u`
- **THEN** the list holds `trivy-image-devcontainer`, `trivy-image-mcp-server`, `trivy-image-runner` and `trivy-image-service`, and no other category, because `sort -u` lists each distinct category once across all pages

#### Scenario: A finding in the runner image reports and stops no build
- **WHEN** the Runner Image job scans a runner image whose devtools tool binaries hold a fixed HIGH finding
- **THEN** the scan step exits 0, the job log shows the finding in a table, and code scanning lists the finding under `trivy-image-runner`
