## MODIFIED Requirements

### Requirement: The image jobs scan with the action
The image jobs of `ci.yml`, the `Verify` job of `release-image.yml`, the `devcontainer-smoke` job of `publish.yml`, `devcontainer-image.yml`, and the scan job of `image-scan-pr.yml` SHALL call `.github/actions/image-scan`. The Service and MCP Server build scans SHALL use exit code 1. The Runner, DevContainer, weekly rescan and pull request scans SHALL use exit code 0.

#### Scenario: The image workflows are validated
- **WHEN** a developer runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** the command exits 0 and reports no finding in the image workflows

#### Scenario: Code scanning holds each image
- **WHEN** a person runs `uv run devops gh api --paginate 'repos/dan-petty/devops-cli/code-scanning/analyses?ref=refs/heads/main&tool_name=Trivy&per_page=100' --jq '.[].category' | sort -u`
- **THEN** the list holds `trivy-image-devcontainer`, `trivy-image-mcp-server`, `trivy-image-runner` and `trivy-image-service`, and no other category, because `sort -u` lists each distinct category once across all pages

#### Scenario: A finding in the runner image reports and stops no build
- **WHEN** the Runner Image job scans a runner image whose devtools tool binaries hold a fixed HIGH finding
- **THEN** the scan step exits 0, the job log shows the finding in a table, and code scanning lists the finding under `trivy-image-runner`

## ADDED Requirements

### Requirement: A pull request uploads each Trivy image category of main
The Trivy image categories that a pull request uploads SHALL equal the four Trivy image categories that `main` holds, so the `Trivy` code scanning check of the pull request ends `success` or `failure` and its title holds no `configurations not found`. A pull request that changes none of the image inputs of `ci.yml` SHALL upload no Trivy image category, so no `Trivy` check run starts for it.

#### Scenario: A pull request that changes only src ends the check with a result
- **WHEN** a person runs `uv run devops gh api 'repos/dan-petty/devops-cli/commits/<head sha>/check-runs?per_page=100' --jq '.check_runs[] | select(.name=="Trivy") | {conclusion, title: .output.title}'` for the head of a pull request that changes only files under `src/`
- **THEN** the command prints a `conclusion` of `success` or `failure`, and the `title` holds no `configurations not found`

#### Scenario: A pull request that changes only docs starts no check
- **WHEN** a person runs `uv run devops gh api 'repos/dan-petty/devops-cli/commits/<head sha>/check-runs?per_page=100' --jq '.check_runs[].name'` for the head of a pull request that changes only files under `docs/`
- **THEN** the list holds no `Trivy` check run

#### Scenario: Main holds no stale category
- **WHEN** a person runs `uv run devops gh api --paginate 'repos/dan-petty/devops-cli/code-scanning/analyses?ref=refs/heads/main&tool_name=Trivy&per_page=100' --jq '.[] | select(.category=="trivy-image-uv-seed") | .id'`
- **THEN** the command prints nothing and exits 0
