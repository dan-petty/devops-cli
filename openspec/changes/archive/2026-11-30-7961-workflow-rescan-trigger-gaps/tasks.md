# Tasks

## 1. Workflows
Kind: other.

- [x] 1.1 Add `uv-seed` to the matrix of `image-rescan.yml`
  - Verification: `$ uv run devops ci --check --only actionlint,zizmor`
- [x] 1.2 Add `.node-version` and `.trivyignore.yaml` to the paths of `devcontainer-image.yml`
  - Verification: `$ uv run devops ci --check --only actionlint,zizmor`
- [x] 1.3 Run `copilot-setup-steps.yml` on push only for `main`, with one concurrency group for each ref
  - Verification: `$ uv run devops ci --check --only actionlint,zizmor`
- Pending a person: after the merge, run `Image Rescan` by hand and read that `Rescan Image (uv-seed)` passes.

## 2. Documents
Kind: other.

- [x] 2.1 Name the new sets in the DevContainer image and image rescan sections of `docs/SDLC.md`
  - Verification: `$ uv run devops ci --check --only docs,openspec`
