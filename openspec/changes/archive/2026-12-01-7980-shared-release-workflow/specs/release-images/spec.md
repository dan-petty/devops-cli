## MODIFIED Requirements

### Requirement: Each image promotes on its own
`.github/workflows/publish.yml` SHALL call `release-image.yml` from one job whose matrix names `service`, `runner`, `mcp-server` and `uv-seed`, with `fail-fast: false`. A failed job of one image MUST NOT cancel or skip a job of another image.

#### Scenario: The workflows are validated
- **WHEN** a developer runs `uv run devops ci --check --only actionlint,zizmor`
- **THEN** the command exits 0, and actionlint checks each input of the call against the inputs of `release-image.yml`

#### Scenario: One image fails Verify
- **WHEN** the `Verify` job of one image fails in a release run
- **THEN** `uv run devops gh run view <run_id>` shows the `Build`, `Verify` and `Attest & Tag` jobs of the other images as passed, and the failed image has no new tag
