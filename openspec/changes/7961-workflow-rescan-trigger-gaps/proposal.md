# Proposal: #7961

## Why

Three workflows have gaps (#7961). The daily rescan does not scan the published `uv-seed` image. A pull request that changes only `.node-version` or `.trivyignore.yaml` starts no `DevContainer Image` run, although the job reads both files. One commit of a pull request branch starts two `Copilot Setup Steps` runs.

## What Changes

- `.github/workflows/image-rescan.yml`: the matrix gets `uv-seed`.
- `.github/workflows/devcontainer-image.yml`: `on.pull_request.paths` gets `.node-version` and `.trivyignore.yaml`.
- `.github/workflows/copilot-setup-steps.yml`: `push` runs only for `main`, and the workflow gets one concurrency group for each ref, which cancels the older run.
- `docs/SDLC.md`: the sections of the DevContainer image and of the image rescan name the new sets.

The change adds the check `Rescan Image (uv-seed)` to the daily run. It changes no required check. It fits one pull request.

## Capabilities

- Modified: `ci-image-scan`, `ci-devcontainer-image`.

No requirement of `openspec/specs/` names the triggers of `Copilot Setup Steps`, and this change adds none.

## Impact

- Code scanning gets a daily analysis of the category `trivy-image-uv-seed`.
- A pull request that changes `.node-version` or `.trivyignore.yaml` starts a `DevContainer Image` run, which is not required and took 6 to 12 minutes in the runs of 2026-11-30. From 2026-11-01 to 2026-11-30, 27 commits of `main` changed `.trivyignore.yaml`, and 24 of them changed no path of the old filter.
- A push to a branch that has no pull request starts no `Copilot Setup Steps` run. A manual run still tests a branch.
- The change deletes no code.

## Feasibility

- The job `image` of `release.yml` has the matrix entry `uv-seed`, and `release-image.yml` puts the tag `latest` on each digest. Run 46355724738 of `Image Rescan` has four jobs and none for `uv-seed`.
- `skopeo inspect --no-creds` resolved `uv-seed:latest`, with one layer of 351,020,393 bytes. The rescan needs no new permission.
- Trivy 0.76.2, the version that the action `image-scan` pins, ran on `uv-seed:latest` with the arguments of the action, `--image-src remote` and an empty database cache. It ended in 20 s with exit code 0, found Python packages and reported 0 results. The step of the job has 8 minutes, and the scan has `--timeout 3m`.
- The actions `devcontainer-image` and `devcontainer-smoke` set `node-version-file: .node-version`. The input `ignore-file` of the action `image-scan` has the default `.trivyignore.yaml`, and `devcontainer-image.yml` gives no other value.
- Trivy 0.76.2 with an ignore file that is not valid YAML and `--exit-code 0` ended with a `filter error` and exit code 1. So a pull request run tests the ignore file, also when the scan only reports findings.
- Commit `8ef5de1364186aedff8db5346024d3d5109a1ce3` has the setup run 46482898847 for `push` and the run 46482917767 for `pull_request`.
- The GitHub page "Customize the agent environment" says that the agent reads six settings of the job `copilot-setup-steps`: `steps`, `permissions`, `runs-on`, `services`, `snapshot` and `timeout-minutes`. This change touches none of them.

## Existing Tool Considered

The `branches` and `paths` filters, `strategy.matrix` and `concurrency` of GitHub Actions cover the need. The change builds no tool.
