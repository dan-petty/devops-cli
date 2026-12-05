## MODIFIED Requirements

### Requirement: Each image promotes on its own
`.github/workflows/publish.yml` SHALL call `release-image.yml` from one job whose matrix names `service`, `runner`, `mcp-server` and `uv-seed`, with `fail-fast: false`. A failed job of one image MUST NOT cancel or skip a job of another image.

#### Scenario: The workflows are validated
- **WHEN** a developer runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** the command exits 0, and actionlint checks each input of the call against the inputs of `release-image.yml`

#### Scenario: One image fails Verify
- **WHEN** the `Verify` job of one image fails in a release run
- **THEN** `uv run devops gh run view <run_id>` shows the `Build`, `Verify` and `Attest & Tag` jobs of the other images as passed, and the failed image has no new tag

### Requirement: Verify can write no package
The `Verify` job SHALL pull the pushed digest, run the smoke test of the image that `ci.yml` runs, and scan the digest with `.github/actions/image-scan`. It SHALL hold only `contents: read`, `packages: read` and `security-events: write`, and MUST NOT get an OIDC token.

#### Scenario: zizmor reports no excess permission
- **WHEN** a developer runs `uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** the command exits 0 and reports no finding in `.github/workflows/release-image.yml`
