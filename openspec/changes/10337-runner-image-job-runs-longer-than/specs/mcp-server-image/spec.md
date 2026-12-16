# Spec Delta

## MODIFIED Requirements

### Requirement: The release gate equals the pull request gate
The smoke test of the release job SHALL equal that of job `Runner Image` in `image.yml` (sharing `smoke.Dockerfile` and `.github/scripts/image-smoke.sh`), and both jobs SHALL scan the image with Trivy under the category `trivy-image-mcp-server`.

#### Scenario: Same smoke test and scan
- **WHEN** A developer compares the `Runner Image` job of `.github/workflows/image.yml` with the `Verify` job of `.github/workflows/release-image.yml`.
- **THEN** Both call `.github/actions/image-smoke`, which runs `.github/scripts/image-smoke.sh`, and upload SARIF under `trivy-image-mcp-server`.
