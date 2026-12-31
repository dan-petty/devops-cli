# Tasks

## 1. Keep and read the copies

Kind: workflows. Changes: `.github/workflows/trivy-db.yml`, `.github/workflows/image.yml` and `.github/actions/image-scan/action.yml`.

- [x] 1.1 Call `trivy-db.yml` two times a day at the commit of the release v0.31.0, and call `image.yml` at the same release
  - Verification: `$ zizmor --offline .github/workflows/trivy-db.yml .github/workflows/image.yml`
- [x] 1.2 Give the copies to the scan of the devcontainer image through the input `database-dir`
  - Verification: `$ yq '.inputs."database-dir".default' .github/actions/image-scan/action.yml`

## 2. Add them to the documents

Kind: documents. Changes: `docs/SDLC.md`.

- [x] 2.1 Name the workflow in `docs/SDLC.md`
  - Verification: `$ grep -n 'trivy-db.yml' docs/SDLC.md`

## 3. Archive the change

- [x] 3.1 Archive the change in the last commit of the pull request
  - Verification: `$ ls openspec/changes/archive | grep -- -12243-trivy-db-daily`

## Workflow follow-up

- Pending an agent: after the merge, start `Trivy Databases` one time, then read the logs of the image jobs of the next pull request. The check passes when no log holds `Downloading artifact`.
