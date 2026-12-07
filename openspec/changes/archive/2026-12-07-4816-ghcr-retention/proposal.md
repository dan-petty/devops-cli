# One retention workflow for the four image packages in GHCR

## Why

Closes #4816. Nothing deletes old versions of the service, runner and mcp-server packages. About 14 releases a day add a version tag and a `sha256-*` attestation tag to each package, and a failed verify leaves an untagged digest in a public package. `cleanup-devcontainer.yml` covers the devcontainer package only, and its `pr-*` tag code has no target since no workflow pushes those tags (#1895).

## What Changes

- `.github/workflows/cleanup-devcontainer.yml` becomes `.github/workflows/ghcr-retention.yml`, named `GHCR Retention`. It runs `dataaxiom/ghcr-cleanup-action` (same SHA pin) on `devops-cli/devcontainer`, `devops-cli/service`, `devops-cli/runner` and `devops-cli/mcp-server`. It deletes untagged images, orphaned images, ghost images and `sha256-*` tags older than 30 days, and keeps `latest`, `buildcache` and `v*`.
- The `pr-*` tag resolution, the open pull request query, the `pull-requests: read` permission and the `pr_number` and `tag` inputs go. The daily schedule and the `dry_run` input stay.
- The comment in `devcontainer-image.yml` that names the 04:00 cleanup names the new workflow.
- The scorecard spec names the new file in its top-level permission requirement, and the new capability `ghcr-retention` states the retention rules.

## Capabilities

- `ghcr-retention`: the retention workflow and its rules.
- `ci-openssf-scorecard`: the top-level permission requirement names `ghcr-retention.yml`.

## Impact

Each package stays bounded. A registry copy of an attestation older than 30 days is gone, and the GitHub attestation store still holds the attestation, which keys it by subject digest. A person runs the workflow once with `dry_run: true` before the first real run, because the agent token has no `read:packages` scope.

## Feasibility

- The attestation store answers for releases older than 30 days: `devops gh api repos/dan-petty/devops-cli/attestations/sha256:<digest>` returned 1 attestation for `service:v0.60.0` (2026-11-04) and 1 for `service:v0.10.0` (2026-10-28). The `devops gh` group has no `attestation` command, so the check reads the store through its REST route.
- The action pin and its inputs (`packages`, `delete-untagged`, `delete-tags`, `exclude-tags`, `older-than`, `delete-ghost-images`, `delete-orphaned-images`, `dry-run`) are the ones the current workflow already uses.

## Existing Tool Considered

`dataaxiom/ghcr-cleanup-action` is open and maintained, and the workflow already pins it. Its inputs cover each rule, so the change writes no code. It keeps no `sha256-*` tag because a `v*` tag shares its digest, and the attestation check above covers that gap. Build cost with no tool: about 60k tokens and 4 hours.
