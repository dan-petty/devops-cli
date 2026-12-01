## MODIFIED Requirements

### Requirement: The release publishes the MCP server image
The release SHALL build the `mcp-server` target one time and push it by digest, then smoke-test, scan, attest and tag that digest, in that order, only in the run that creates a release. It SHALL tag the image with the release tag and `latest`. The build SHALL set `no-cache-filters: mcp-server`.

#### Scenario: Publish job order
- **WHEN** a person reads the `Publish / MCP Server Image` jobs of the first release after the merge with `uv run devops gh run view <run_id>`
- **THEN** `Build` ran first, then `Verify`, then `Attest & Tag`, and `docker buildx imagetools inspect ghcr.io/dan-petty/devops-cli/mcp-server:latest` gives the digest that `Build` pushed

### Requirement: The release gate equals the pull request gate
The smoke test of the release job SHALL equal that of job `mcp-server-image` in `ci.yml`, and both jobs SHALL scan the image with `.github/actions/image-scan` under the category `trivy-image-mcp-server`.

#### Scenario: Same smoke test and scan
- **WHEN** A developer compares the two jobs and runs `git grep -c 'category: trivy-image-mcp-server' .github/workflows/ci.yml .github/workflows/publish.yml`.
- **THEN** The smoke test scripts are equal, and the command prints a count of 1 for each file.

### Requirement: Each image of this repository in k8s has a publish job
Each value of the keys `image` and `imageName` under `k8s/` that starts with `ghcr.io/dan-petty/devops-cli/` SHALL name an image that a job of `publish.yml` attests.

#### Scenario: Manifest names an unpublished image
- **WHEN** A manifest under `k8s/` names `ghcr.io/dan-petty/devops-cli/<name>` and no job of `publish.yml` attests `<name>`.
- **THEN** The test fails and names the image and the file.
