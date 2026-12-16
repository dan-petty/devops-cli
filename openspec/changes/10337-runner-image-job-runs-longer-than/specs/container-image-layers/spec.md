# Spec Delta

## MODIFIED Requirements

### Requirement: A pull request builds the images and pushes none
The `service-image` job of `image.yml` SHALL build with the Buildx builder of the reusable image workflow, and the `runner-image` job SHALL build the `runner` and `mcp-server` targets with the Buildx `docker` driver. Both jobs SHALL load each image into the Docker Engine of the runner, push nothing, and read the registry cache that the release writes.

#### Scenario: The build reads the cache
- **WHEN** a person reads the log of the `Runner Image` job of a pull request that changes no dependency
- **THEN** the dependency stages show as `CACHED`, and the log holds `importing cache manifest from ghcr.io/dan-petty/devops-cli/runner:buildcache`

## ADDED Requirements

### Requirement: The Runner Image job builds in the Docker Engine
The `runner-image` job of `image.yml` SHALL build the `runner` and `mcp-server` targets in the Docker Engine of the runner with the Buildx `docker` driver, so no step copies an image to the Docker Engine as a tar file.

#### Scenario: A pull request run of image.yml
- **WHEN** a person reads the `Runner Image` job of a pull request run of `image.yml`
- **THEN** the job log shows the Buildx `docker` driver and holds no `sending tarball` line
