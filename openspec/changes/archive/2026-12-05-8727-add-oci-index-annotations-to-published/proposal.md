# Proposal: #8727

## Why
All five published `devops-cli` container packages on GHCR (`service`, `runner`, `mcp-server`, `uv-seed`, `devcontainer`) show no description on their GitHub package pages (#8727). Their builds push an OCI image index (`application/vnd.oci.image.index.v1+json`) with SBOM and provenance attestations, while `docker/metadata-action` sets only image config `labels` and `actions/attest` pushes an unannotated `sha256-<digest>` referrers index that GHCR shows as the newest package version.

## What Changes
- Set `DOCKER_METADATA_ANNOTATIONS_LEVELS: index` and `annotations:` matching `labels:` in `.github/workflows/release-image.yml`, `.github/workflows/publish.yml`, and `.github/workflows/devcontainer-image.yml`, and include `org.opencontainers.image.revision` in `publish.yml`.
- Add optional `annotations` input and `--annotation` flags to `.github/actions/devcontainer-image/action.yml`.
- Add `Annotate the Attestation Referrers Index` after tagging in `.github/workflows/release-image.yml` and `.github/workflows/publish.yml` to copy the index annotations onto `sha256-<digest>` after dry-run verification that `.manifests` and `org.opencontainers.image.description` match.
- Update `RELEASE_CYCLE.md` to document referrers-index annotation.
- CI workflow and documentation change (`skip_specs: true`); fits in one pull request.

## Capabilities
None (`skip_specs: true`).

## Impact
- `.github/actions/devcontainer-image/action.yml`
- `.github/workflows/devcontainer-image.yml`
- `.github/workflows/publish.yml`
- `.github/workflows/release-image.yml`
- `RELEASE_CYCLE.md`

## Feasibility
Confirmed against live GHCR manifests, GitHub package pages, and upstream docs:
- Inspecting `ghcr.io/dan-petty/devops-cli/service:latest` (and `runner`, `mcp-server`, `uv-seed`, `devcontainer`) shows `application/vnd.oci.image.index.v1+json` with `annotations: null` and `sha256-<digest>` referrers indexes with `annotations: null`, while `config.Labels` holds all `org.opencontainers.image.*` keys.
- `docker/metadata-action` `src/meta.ts:532-538` reads `this.inputs.annotations` (not `this.inputs.labels`) for `getAnnotations()`.
- `dan-petty/devtools` `.github/workflows/image.yml` uses `DOCKER_METADATA_ANNOTATIONS_LEVELS: index` and `docker buildx imagetools create --annotation` on `sha256-<digest>`, and its GHCR page renders the package description.

## Existing Tool Considered
- `docker/metadata-action` v6.2.0 (`DOCKER_METADATA_ANNOTATIONS_LEVELS: index` and `annotations:` output) and `docker/buildx` (`--annotation` and `imagetools create --dry-run`) cover metadata generation and referrers-index annotation with zero custom runtime code. No internal code is deleted.
