## MODIFIED Requirements

### Requirement: One build per image
The release SHALL build each of the service, runner and mcp-server images in one job of `.github/workflows/release-image.yml` and push that build by digest, with no tag, an SBOM and provenance `mode=max`. It MUST NOT build an image a second time to load, smoke-test or scan it. The revision label of the image SHALL be the commit that the release tags.

#### Scenario: The release run builds each image once
- **WHEN** a person reads the logs of the first release after the merge with `uv run devops gh run view <run_id> --log`
- **THEN** the `Build` job of each image shows one `exporting manifest list` digest, and the `Verify` and `Attest & Tag` jobs of that image name the same digest

### Requirement: Each image promotes on its own
`.github/workflows/publish.yml` SHALL call `release-image.yml` from one job whose matrix names `service`, `runner` and `mcp-server`, with `fail-fast: false`. A failed job of one image MUST NOT cancel or skip a job of another image.

#### Scenario: The workflows are validated
- **WHEN** a developer runs `uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- **THEN** the command exits 0, and actionlint checks each input of the call against the inputs of `release-image.yml`

#### Scenario: One image fails Verify
- **WHEN** the `Verify` job of one image fails in a release run
- **THEN** `uv run devops gh run view <run_id>` shows the `Build`, `Verify` and `Attest & Tag` jobs of the other images as passed, and the failed image has no new tag
