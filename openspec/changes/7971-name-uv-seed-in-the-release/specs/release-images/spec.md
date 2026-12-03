## MODIFIED Requirements

### Requirement: One build per image
The release SHALL build each of the service, runner, mcp-server and uv-seed images in one job of `.github/workflows/release-image.yml` and push that build by digest, with no tag, an SBOM and provenance `mode=max`. It MUST NOT build an image a second time to load, smoke-test or scan it. The revision label of the image SHALL be the commit that the release tags.

#### Scenario: The release run builds each image once
- **WHEN** a person reads the logs of the first release after the merge with `uv run devops gh run view <run_id> --log`
- **THEN** the `Build` job of each image shows one `exporting manifest list` digest, and the `Verify` and `Attest & Tag` jobs of that image name the same digest
