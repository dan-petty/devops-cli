## MODIFIED Requirements

### Requirement: The release publishes the runner image
The release SHALL build the `runner` target of `Dockerfile` one time, push it by digest as `ghcr.io/<repository>/runner`, run the smoke test on that digest, scan it with Trivy for HIGH and CRITICAL findings, attest its provenance, and tag the attested digest with the release tag and `latest`. `image.yml` SHALL build, smoke-test and scan the same target on a pull request, push nothing, and run only when image content changed.

#### Scenario: The release workflow is read
- **WHEN** a person reads the `Runner Image` jobs of the first release after the merge with `uv run devops gh run view <run_id> --log`
- **THEN** `Build` pushed one digest, `Verify` started and scanned that digest, `Attest` attested it, and `Publish / Tag the Images and Publish the Release` put the release tag and `latest` on it

#### Scenario: The pull request check is read
- **WHEN** `uv run pre-commit run actionlint --all-files --hook-stage manual && uv run pre-commit run zizmor --all-files --hook-stage manual` validates `.github/workflows/image.yml`
- **THEN** the workflow validates cleanly with `targets` holding `runner`, `bake-file: docker-bake.hcl`, and `on.pull_request.paths` change gating
