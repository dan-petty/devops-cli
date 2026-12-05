# Tasks

## 1. Workflow and Action Annotations

Kind: other.

- [x] 1.1 Add optional `annotations` input and `--annotation` flags to `.github/actions/devcontainer-image/action.yml`, and set `DOCKER_METADATA_ANNOTATIONS_LEVELS: index` and `annotations` in `.github/workflows/devcontainer-image.yml`, `.github/workflows/publish.yml`, and `.github/workflows/release-image.yml`.
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files && uv run pre-commit run zizmor --hook-stage manual --all-files`
- [x] 1.2 Add `Annotate the Attestation Referrers Index` after tagging in `.github/workflows/publish.yml` and `.github/workflows/release-image.yml`, and verify workflow contracts.
  - Verification: `$ uv run pytest tests/invariants/test_workflow_contracts.py`

## 2. Documents

Kind: other.

- [x] 2.1 Update `RELEASE_CYCLE.md` to document annotating the attestation referrers index `sha256-<digest>`.
  - Verification: `$ uv run devops docs check`

Pending an agent: after the next release publish on `main`, inspect `ghcr.io/dan-petty/devops-cli/service:latest` (and `runner`, `mcp-server`, `uv-seed`, `devcontainer`) and its `sha256-<digest>` referrers index to confirm `org.opencontainers.image.*` annotations appear and the GHCR package page displays the description.
