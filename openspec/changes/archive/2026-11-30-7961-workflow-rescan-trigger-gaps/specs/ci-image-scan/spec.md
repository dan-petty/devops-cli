## MODIFIED Requirements

### Requirement: Daily rescan of published images
The workflow `.github/workflows/image-rescan.yml` SHALL run daily at 04:45 UTC on a matrix across each image that `release.yml` publishes: `service`, `runner`, `mcp-server`, `uv-seed` and `devcontainer`. It SHALL scan each image from `ghcr.io` with exit code 0 and upload SARIF under category `trivy-image-<name>`.

#### Scenario: Rescan workflow lint
- **WHEN** a developer runs `uv run devops ci --check --only actionlint,zizmor`
- **THEN** the command exits 0 and reports no finding for `.github/workflows/image-rescan.yml`

#### Scenario: The rescan covers the uv seed image
- **WHEN** a person runs the `Image Rescan` workflow by hand on `main`
- **THEN** the job `Rescan Image (uv-seed)` succeeds, and code scanning holds an analysis of the category `trivy-image-uv-seed`
