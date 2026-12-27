# mcp-server-image Specification

## Purpose
The container image target for the MCP server that serves role-scoped tool sets to cluster jobs.

## Requirements

### Requirement: Runtime user and directories
The `mcp-server` target SHALL run as user `1000:1000` and SHALL keep the data directory under `HOME`.

#### Scenario: Runtime user is non-root
- **WHEN** the stage `mcp-server-smoke` of `smoke.Dockerfile` runs `id -u` on the image
- **THEN** the command prints `1000`, and the build of the stage fails when it prints another value

### Requirement: MCP server image gate
The `mcp-server` image SHALL pass the vulnerability gate, which fails on a CRITICAL finding that has a fix, and its unpacked layers SHALL stay at or below 3,000,000,000 bytes. A HIGH finding SHALL stay in the report of the scan.

#### Scenario: Image gate passes
- **WHEN** CI builds the `mcp-server` image.
- **THEN** the gate of `trivy image` for CRITICAL findings exits 0 and the sizes of `docker history` add up to at most 3,000,000,000 bytes.

### Requirement: Default Docker build stays on service
The `service` stage SHALL stay the last stage of the `Dockerfile`.

#### Scenario: Service stage is last
- **WHEN** `uv run pre-commit run hadolint --all-files --hook-stage manual` lints `Dockerfile` and `docker build .` builds the default target
- **THEN** `hadolint` exits 0 and the default last stage is `service` after `mcp-server`

### Requirement: The release publishes the MCP server image
The release SHALL build the `mcp-server` target one time and push it by digest, then smoke-test, scan and attest that digest, and then tag it, in that order, only in the run that creates a release. It SHALL tag the image with the release tag and `latest`. The build SHALL set `no-cache-filters: mcp-server`.

#### Scenario: Publish job order
- **WHEN** a person reads the `Publish / MCP Server Image` jobs of the first release after the merge with `uv run devops gh run view <run_id>`
- **THEN** `Build` ran first, then `Verify`, then `Attest`, then `Publish / Tag the Images and Publish the Release`, and `docker buildx imagetools inspect ghcr.io/dan-petty/devops-cli/mcp-server:latest` gives the digest that `Build` pushed

### Requirement: The release gate equals the pull request gate
The smoke test of the release job SHALL equal that of job `Runner Image` in `image.yml` (sharing `smoke.Dockerfile` and `.github/scripts/image-smoke.sh`), and both jobs SHALL scan the image with Trivy under the category `trivy-image-mcp-server`.

#### Scenario: Same smoke test and scan
- **WHEN** A developer compares the `Runner Image` job of `.github/workflows/image.yml` with the `Verify` job of `.github/workflows/release-image.yml`.
- **THEN** Both run `.github/scripts/image-smoke.sh`, the release through `.github/actions/image-smoke`, and upload SARIF under `trivy-image-mcp-server`.

### Requirement: Each image of this repository in k8s has a publish job
Each value of the keys `image` and `imageName` under `k8s/` that starts with `ghcr.io/dan-petty/devops-cli/` SHALL name an image that a job of `publish.yml` attests.

#### Scenario: Manifest names an unpublished image
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run pre-commit run actionlint --all-files --hook-stage manual` validate `k8s/devops` and `.github/workflows/publish.yml`
- **THEN** every `ghcr.io/dan-petty/devops-cli/<name>` image reference in `k8s/` has an attesting job in `publish.yml`

### Requirement: The MCP server image builds on the Service image layers
The `Dockerfile` SHALL add an `mcp-server` target that builds on `mcp-server-deps`, which builds on `service-deps` and so on `python:3.14-slim-trixie`, as the Service image does. It SHALL NOT build on the `runner` stage, and it SHALL hold no uv and no dev dependency.

#### Scenario: The target holds no build tool
- **WHEN** a person builds `--target mcp-server` and runs `docker run --rm --entrypoint sh <image> -c 'command -v uv'`
- **THEN** the build exits 0 and the command exits non-zero

### Requirement: The MCP server image copies its cluster tools from the devtools image
The `mcp-server` target SHALL copy `kubectl` and `helm` from the devtools image that the `Dockerfile` pins by digest, and SHALL hold gh, git and OpenSpec as the Service image does. The `Dockerfile` SHALL name no version of these tools.

#### Scenario: The cluster tools run
- **WHEN** the stage `mcp-server-smoke` of `smoke.Dockerfile` runs `kubectl version --client` and `helm version` on the image
- **THEN** each command exits 0 and prints the version of the devtools image

### Requirement: The commands import with no dev-only package
Each module of `devops_cli.commands` SHALL import in an install with no `dev` dependency group, such as the `mcp-server` image.

#### Scenario: Dev-only packages are blocked
- **WHEN** a Python process blocks `grafana_foundation_sdk` and imports each module of `devops_cli.commands`
- **THEN** no import fails

### Requirement: The MCP server image reaps the orphans of a command
The entrypoint of the MCP server image SHALL start `devops` under an init process that is PID 1 of the container and reaps each orphaned child process.

#### Scenario: A command leaves an orphan
- **WHEN** a command in an MCP server container ends while a child process of it still runs, and that child then ends
- **THEN** no process of the container is in state `Z` one second later

#### Scenario: The image loses the init
- **WHEN** the first program of the entrypoint of the built MCP server image does not reap an orphan
- **THEN** the smoke check of the MCP server image fails
