# Design

## Decisions

### Keep the release tags, delete the rest after 30 days

The owner decision of 2026-11-19: keep every `v*` tag, `latest` and `buildcache`, and delete untagged images and `sha256-*` tags older than 30 days. The young untagged digest of a release in progress stays for 30 days (#1895).

### One workflow, four packages

The file, the name and the concurrency group name the retention, not one package. The `packages` input lists the four packages.

### The attestation store keeps the attestations

The release attests each image to the GitHub attestation store, which keys a record by the subject digest. The `sha256-*` registry tag is a copy, so its deletion removes no record. The check read the store for two releases older than 30 days and found one attestation each.

### No code for the pull request tags

No workflow pushes `pr-*` tags, so the resolution code, the `gh pr list` query and the `pull-requests: read` permission have no target and go.

## Rejected alternatives

- Delete every version older than 30 days. Rejected: it deletes the release tags and the release history.
- Keep every version. Rejected: each package grows by about 14 versions a day.
- A `devops gh api` pruner. Rejected: it adds code to build and keep for deletion that the action does.
- Delete the workflow. Rejected: it leaves the four packages with no retention.
- Keep `main` in `exclude-tags`. Rejected: no package holds a `main` tag.
