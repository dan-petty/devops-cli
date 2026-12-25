# Design

## Decisions

- `actions/attest` is the one tool that signs an image, and `gh attestation verify` is the one tool that checks it. The signature uses the OIDC identity of the job, so the project keeps no key.
- `publish.yml` takes the pin of `release-image.yml`, so one update moves both files.
- The step sets no `NODE_OPTIONS`. The wrapper sets `--max-http-header-size=32768` for the action. The step of `release-image.yml` has no such option, and it passed for three images in the release run 51639150567.
- `_matched_group_tool` of `src/devops_cli/telemetry/usage_error_report.py` keeps its match by prefix, because the spec `usage-error-ranking` asks for it.

## Rejected alternatives

- Install cosign in the images. No workflow and no manifest calls the two commands, and no tag on GHCR ends in `.sig` or `.att`, the endings of cosign 2. The images get one more binary to pin and to scan, and nothing uses it.
- Keep `devops docker verify` as a wrapper of `gh attestation verify`. The section `Signer of each image` of `RELEASE_CYCLE.md` gives the full command in three lines, and `gh` is in the devtools image.
- Keep `actions/attest-build-provenance` in `publish.yml`. Its version 4.2.2 runs `actions/attest` 4.2.1, and `release-image.yml` runs 4.2.2. So one release signs its images with two versions of one tool.
