# Tasks

## 1. Repair the manual build

Kind: configuration. Changes: `.github/workflows/devcontainer-image.yml`.

- [x] 1.1 The step `Extract Metadata for DevContainer Image` sets no annotation level, and a comment gives the reason
  - Verification: `$ ! grep -n 'DOCKER_METADATA_ANNOTATIONS_LEVELS' .github/workflows/devcontainer-image.yml`
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run zizmor --hook-stage manual --all-files`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run devops gh api --method POST 'repos/dan-petty/devops-cli/actions/workflows/devcontainer-image.yml/dispatches' -f ref=main` and read the run. The jobs `DevContainer Image` and `Upload Scan SARIF` end with success. Post the result in one comment on the item.
