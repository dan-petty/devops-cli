# Spec Delta

## ADDED Requirements

### Requirement: The Dev Containers CLI build keeps its own registry cache
The action SHALL give the `cache-from-cli` input to the `docker buildx build` of the `devcontainers-cli` stage and the
`cache-to-cli` input to that same build. `devcontainer-image.yml` SHALL pass `cache-from-cli` of
`type=registry,ref=ghcr.io/${{ github.repository }}/devcontainer:buildcache-cli` and no cache write. `publish.yml`
SHALL pass that read and a `cache-to-cli` of the same ref with `mode=max`.

#### Scenario: A pull request run reads the CLI cache and writes none
- **WHEN** `uv run devops gh run view <run_id> --log` reads the log of a `pull_request` run of `DevContainer Image`
  that follows a release which wrote the cache
- **THEN** the log shows the import of `ghcr.io/dan-petty/devops-cli/devcontainer:buildcache-cli` in the step
  `Copy the Dev Containers CLI from the devtools image` and the import of
  `ghcr.io/dan-petty/devops-cli/devcontainer:buildcache`, and no step of the run shows an export of a cache

#### Scenario: A release run writes the CLI cache
- **WHEN** `uv run devops gh run view <run_id> --log` reads the log of the `Build DevContainer Image` job of a
  `publish.yml` run
- **THEN** the log shows the export of `ghcr.io/dan-petty/devops-cli/devcontainer:buildcache` and of
  `ghcr.io/dan-petty/devops-cli/devcontainer:buildcache-cli`, each with `mode=max`

### Requirement: The action gates the SBOM and the provenance on an attest input
The action SHALL take the input `attest` with the default `true`. The step
`Build the project layer and push the final image by digest` SHALL pass `--sbom=true` and
`--provenance=mode=max` when `attest` is `true`, and SHALL pass `--sbom=false` and `--provenance=false` when it is
`false`. `devcontainer-image.yml` SHALL pass `attest: "false"`, and `publish.yml` SHALL pass no `attest` value.

#### Scenario: A pull request run attests nothing
- **WHEN** `uv run devops gh run view <run_id> --log` reads the log of a `pull_request` run of `DevContainer Image`
- **THEN** the log of the step `Build the project layer and push the final image by digest` shows `--sbom=false` and
  `--provenance=false`, and the run shows no `--sbom=true` and no `--provenance=mode=max`

#### Scenario: A release run keeps the attestation
- **WHEN** `uv run devops gh run view <run_id> --log` reads the log of the `Build DevContainer Image` job of a
  `publish.yml` run
- **THEN** the log of the step `Build the project layer and push the final image by digest` shows `--sbom=true` and
  `--provenance=mode=max`, and `uv run devops gh api repos/:owner/:repo/attestations/<digest>` names
  `.github/workflows/publish.yml@refs/heads/main`
