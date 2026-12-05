# Design

## Decisions
- **Set `DOCKER_METADATA_ANNOTATIONS_LEVELS: index` and mirror custom OCI keys in `annotations:`**: `docker/metadata-action` `src/meta.ts:532-538` generates `annotations` from `inputs.annotations` separately from `inputs.labels`, and `docker buildx imagetools create` supports `index:` annotations while rejecting `manifest:` annotations.
- **Keep `Annotate the Attestation Referrers Index` inline in the `Attest & Tag` jobs**: Neither `publish.yml:devcontainer` nor `release-image.yml:publish` checks out the repository (`actions/checkout`), so an inline step avoids adding a checkout step in jobs holding `packages: write`, `id-token: write`, and `attestations: write`.
- **Dry-run verify `.manifests` and `org.opencontainers.image.description` before pushing `sha256-<digest>`**: Ensures `imagetools create` preserves every attestation descriptor field and writes a non-empty description matching the attested image index.

## Rejected alternatives
- **Pass only `labels:` to `docker/metadata-action`**: Rejected because `src/meta.ts:536-538` ignores `inputs.labels` when building `outputs.annotations`, which would fall back to the repository description instead of each image's custom `org.opencontainers.image.title` and `description`.
- **Add `LABEL` instructions to `Dockerfile` or `.devcontainer/Dockerfile`**: Rejected because `Dockerfile` builds four targets with distinct titles and descriptions, config `Labels` are already populated on all five images, and GHCR reads OCI index annotations rather than config labels for multi-manifest OCI indexes (`sbom: true`, `provenance: mode=max`).
- **Extract `.github/actions/annotate-referrers/action.yml` without checking out**: Rejected because composite local actions require `actions/checkout` in `.github/workflows/publish.yml:234` and `.github/workflows/release-image.yml:186`, which currently run without a repository checkout.
