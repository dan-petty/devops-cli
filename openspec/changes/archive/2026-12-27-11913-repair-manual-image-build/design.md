# Design

## Decisions
Leave the annotation level to `docker/metadata-action`. Its default `manifest` fits an image with no index.

## Rejected alternatives
- **Attach the attestations here too, so the image has an index.** Rejected: #8090 turned them off, because the mean run of 391 s was over the limit of 360 s.
- **Pass no annotations, because nobody reads the image after the run.** Rejected: then no run before a release passes annotations to the build script (`.github/actions/devcontainer-image/action.yml:134-137`).
- **Rewrite `index:` to `manifest:` in the action when `attest` is `false`.** Rejected: more shell code in the action for one of its two callers, and the default needs none.
