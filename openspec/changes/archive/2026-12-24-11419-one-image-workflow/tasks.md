# Tasks

## 1. Move the scan into the image workflow

Kind: other. Changes: `.github/workflows/image.yml`, `.github/workflows/image-scan-pr.yml` (deleted), `.pre-commit-config.yaml`.

- [x] 1.1 `image.yml` holds the job `devcontainer-image-scan`, and `image-scan-pr.yml` is gone
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files`
  - Verification: `$ uv run pre-commit run zizmor --hook-stage manual --all-files`
- [x] 1.2 `.pre-commit-config.yaml` holds no hook `image-scan-paths`
  - Verification: `$ uv run pre-commit validate-config`
  - Verification: `$ ! git grep -n -e image-scan-pr -e image-scan-paths -- .github .pre-commit-config.yaml docs openspec/specs/ci-devcontainer-image openspec/specs/ci-image-scan`

## 2. Correct the documents

Kind: documents. Changes: `docs/SDLC.md`.

- [x] 2.1 The section of the pull request image scan in `docs/SDLC.md` names `image.yml` and its three jobs
  - Verification: `$ uv run devops docs check`
