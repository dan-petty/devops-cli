# Proposal: #11913

## Why
The manual workflow `DevContainer Image` fails in the step `Build and Push DevContainer Image by Digest` (#11913). BuildKit ends with `index annotations not supported for single platform export`.

The workflow passes `attest: "false"` to the build, so the image has a manifest and no index. It also asks `docker/metadata-action` for index annotations, and BuildKit refuses them for such an image. So nobody can build and start a changed image before a release, as `docs/DEVCONTAINER_USAGE.md` describes.

## What Changes
The workflow sets no annotation level, so the six annotations go to the manifest, the default of `docker/metadata-action`. A comment gives the reason. The change has no spec delta, because the scenario "The manual run" of the capability `ci-devcontainer-image` already states the result.

## Capabilities
None.

## Impact
The release does not change: `publish.yml` and `release-image.yml` keep the index level, because their images have attestations and thus an index. The change fits one pull request.

## Feasibility

**Premise verdict:** holds

- Run 51716359889 of 2026-12-25 is the only run since #8090 turned the attestations off. It ends with the error above.
- The build script of `.github/actions/devcontainer-image/action.yml` ran as it is with BuildKit v0.35.2, a local registry and a small Dockerfile. With the index level it ends with the same error. With the manifest level it exits 0, and the manifest in the registry holds the six annotations.
- The README of `docker/metadata-action` v6.2.0 names `manifest` as the default of `DOCKER_METADATA_ANNOTATIONS_LEVELS`.
- Not checked: the steps after the build. They run in the first manual run.

## Existing Tool Considered
The default of `docker/metadata-action` covers the need. The change deletes the setting and adds no code.
