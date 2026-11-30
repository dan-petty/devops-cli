# Proposal: #7961

## Why

Three workflows have gaps (#7961). The daily rescan does not scan the published `uv-seed` image. A pull request that changes only `.node-version` starts no `DevContainer Image` run, although the build action and the smoke action read the file. One commit of a pull request branch starts two `Copilot Setup Steps` runs.

## What Changes

- `.github/workflows/image-rescan.yml`: the matrix gets `uv-seed`.
- `.github/workflows/devcontainer-image.yml`: `on.pull_request.paths` gets `.node-version`.
- `.github/workflows/copilot-setup-steps.yml`: `push` runs only for `main`, and the workflow gets one concurrency group for each ref, which cancels the older run.
- `docs/SDLC.md`: the sections of the DevContainer image and of the image rescan name the new sets.

The change adds the check `Rescan Image (uv-seed)` to the daily run. It changes no required check. It fits one pull request.

## Capabilities

- Modified: `ci-image-scan`, `ci-devcontainer-image`.

No requirement of `openspec/specs/` names the triggers of `Copilot Setup Steps`, and this change adds none.

## Impact

- Code scanning gets a daily analysis of the category `trivy-image-uv-seed`.
- A pull request that changes `.node-version` starts a `DevContainer Image` run, which is not required. The job `DevContainer Image` took 334 s to 487 s in the last 10 successful pull request runs of 2026-11-30.
- `.trivyignore.yaml` stays out of the filter, although the scan of the job reads it. #7961 asked for it, and the premise of that part does not hold (see Feasibility).
- A push to a branch that has no pull request starts no `Copilot Setup Steps` run. A manual run still tests a branch.
- The change deletes no code.

## Feasibility

- The job `image` of `release.yml` has the matrix entry `uv-seed`, and `release-image.yml` puts the tag `latest` on each digest. Run 46355724738 of `Image Rescan` has four jobs and none for `uv-seed`.
- `skopeo inspect --no-creds` resolved `uv-seed:latest`, with a cache layer of 351,020,393 bytes. The rescan needs no new permission.
- Trivy 0.76.2, the version that the action `image-scan` pins, ran on `uv-seed:latest` with the arguments of the action, `--image-src remote` and an empty database cache. It ended in 20 s with exit code 0, found Python packages and reported 0 results. The step of the job has 8 minutes, and the scan has `--timeout 3m`.
- The actions `devcontainer-image` and `devcontainer-smoke` set `node-version-file: .node-version`. The Node.js of that file runs the Dev Containers CLI that builds the image.
- A pull request that changes `.trivyignore.yaml` has a scan with the file before the merge. `IMAGE_CONTENT_PATHS` of the jobs `Service Image` and `Runner Image` of `ci.yml` names it. The pull requests #6574 and #7809 changed it and no path of the old filter, and both jobs ran their scan steps.
- The image scan sets `--scanners vuln`, so it reports no finding that an entry under `misconfigurations:` names. From 2026-11-01 to 2026-11-30, 27 commits of `main` changed `.trivyignore.yaml`. Of these, 24 changed no path of the old filter, and 2 of the 24 changed `vulnerabilities:`.
- Commit `8ef5de1364186aedff8db5346024d3d5109a1ce3` has the setup run 46482898847 for `push` and the run 46482917767 for `pull_request`.
- The GitHub page "Customize the agent environment" says that the agent reads six settings of the job `copilot-setup-steps`: `steps`, `permissions`, `runs-on`, `services`, `snapshot` and `timeout-minutes`. This change touches none of them.

## Existing Tool Considered

The `branches` and `paths` filters, `strategy.matrix` and `concurrency` of GitHub Actions cover the need. The change builds no tool.
