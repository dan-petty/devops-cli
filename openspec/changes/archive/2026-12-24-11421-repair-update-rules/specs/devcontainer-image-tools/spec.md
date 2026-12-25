# devcontainer-image-tools delta

## MODIFIED Requirements

### Requirement: Podman takes the place of Docker
`.devcontainer/image/devcontainer.json` SHALL have only the Features `common-utils` 2 (user `vscode`, uid and gid 1000) and `podman-in-podman` 1 with `dockerCompat`, each with an exact version `x.y.z`, because Renovate reports no update of `:2` or `:1`. Its `remoteEnv` SHALL set `DOCKER_HOST` to `unix:///var/run/docker.sock`. The image SHALL have no Docker CLI and no Docker engine.

#### Scenario: docker runs Podman, and the API socket is rootful Podman
- **WHEN** the smoke action starts the built image with `devcontainer up` and runs `docker version` and `podman --url "$DOCKER_HOST" version` as `vscode`
- **THEN** the post-start check of the Feature passes, `docker version` prints `Podman Engine`, `DOCKER_HOST` is `unix:///var/run/docker.sock`, and the second command prints a `Server:` section

#### Scenario: A new version of a Feature comes as a pull request
- **WHEN** a Feature of `.devcontainer/image/devcontainer.json` publishes a new version, and the next run of CronJob `renovate` ends
- **THEN** Renovate has opened a pull request that changes the version in this file and in `devcontainer-lock.json` beside it, or the Dependency Dashboard issue lists the update
