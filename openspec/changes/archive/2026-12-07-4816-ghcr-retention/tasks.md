# Tasks

## 1. The retention workflow (behavior)

- [x] 1.1 Rename `.github/workflows/cleanup-devcontainer.yml` to `.github/workflows/ghcr-retention.yml`, name it `GHCR Retention`, list the four packages, delete untagged, orphaned and ghost images and `sha256-*` tags older than 30 days, exclude `latest,buildcache,v*`, and remove the `pr-*` code, the `pull-requests: read` permission and the `pr_number` and `tag` inputs.
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- [x] 1.2 Check that the attestation store holds the attestation of a release older than 30 days: `service:v0.60.0` and `service:v0.10.0` each gave 1 attestation.
  - Verification: `$ uv run devops gh api repos/dan-petty/devops-cli/attestations/sha256:ae5e02ec4377e36e8978ad947250de008deab28f182a241da2e6efbf000f7b96 --jq '.attestations|length'`

## 2. The documents (documents)

- [x] 2.1 Name `ghcr-retention.yml` in the comment of `.github/workflows/devcontainer-image.yml` and in the scorecard spec.
  - Verification: `$ uv run devops openspec validate 4816-ghcr-retention --strict`

Pending a person: run `uv run devops gh workflow run ghcr-retention.yml -f dry_run=true`, check that the log lists no `v*`, `latest` or `buildcache` tag, and then run it with `dry_run=false`, because the agent token has no `read:packages` scope.
