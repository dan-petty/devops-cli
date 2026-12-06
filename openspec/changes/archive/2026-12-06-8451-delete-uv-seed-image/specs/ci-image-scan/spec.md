## REMOVED Requirements

### Requirement: Daily rescan of published images
**Reason**: Removes `uv-seed` and its `The rescan covers the uv seed image` scenario from the `image-rescan.yml` rescan matrix.
**Migration**: Replaced below by `Daily rescan of each published image`.

## ADDED Requirements

### Requirement: Daily rescan of each published image
The workflow `.github/workflows/image-rescan.yml` SHALL run daily at 04:45 UTC on a matrix across each image that `publish.yml` publishes: `service`, `runner`, `mcp-server` and `devcontainer`. It SHALL scan each image from `ghcr.io` with exit code 0 and upload SARIF under category `trivy-image-<name>`.

#### Scenario: Rescan workflow lint
- **WHEN** a developer runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** the command exits 0 and reports no finding for `.github/workflows/image-rescan.yml`

#### Scenario: The rescan covers each published image
- **WHEN** a person reads `.github/workflows/image-rescan.yml`
- **THEN** its matrix names `service`, `runner`, `mcp-server` and `devcontainer`, matching `publish.yml`
