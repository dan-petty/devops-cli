## MODIFIED Requirements

### Requirement: Release publishes and verifies the uv-seed image
`.github/workflows/publish.yml` SHALL include `uv-seed` in its `image` matrix (`category: trivy-image-uv-seed`, `scan-exit-code: "1"`), and `.github/workflows/release-image.yml` SHALL smoke-test `seed.json` and offline `--network none` sync in `verify` when `inputs.image == 'uv-seed'`.

#### Scenario: Release workflow checks accept the uv-seed matrix entry and smoke test
- **WHEN** `uv run devops ci --check --only actionlint,zizmor` runs after editing `.github/workflows/publish.yml` and `.github/workflows/release-image.yml`
- **THEN** the command exits 0 and reports no finding in `.github/workflows/publish.yml` or `.github/workflows/release-image.yml`
