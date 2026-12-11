# Proposal

## Why

The `Trivy` code scanning check of a pull request ends `neutral` with the title `<n> configurations not found` (#7654).
Code scanning compares the configurations that the head of a pull request uploads with the configurations that `main`
holds. On 2026-12-06 the check of a pull request that changed no devcontainer input named 2 configurations:
`trivy-image-uv-seed`, whose image #8775 deleted, and `trivy-image-devcontainer`, which no pull request uploads because
`.github/workflows/devcontainer-image.yml:6-7` holds the `workflow_dispatch` trigger only (#9137). The check therefore
carries no result, and each pull request shows a neutral row that names 2 configurations.

## What Changes

- Add `.github/workflows/image-scan-pr.yml`. It runs on a pull request to `main` that changes an input of an image that
  `ci.yml` scans (`.github/workflows/ci.yml:486-505`), and on a manual dispatch. It checks out the repository, logs in
  to `ghcr.io`, and scans the published image `ghcr.io/<repository>/devcontainer:latest` with
  `.github/actions/image-scan` under the category `trivy-image-devcontainer` and the exit code `0`, as
  `.github/workflows/image-rescan.yml:49-55` does. A pull request that uploads a Trivy image category then uploads the
  four categories that `main` holds.
- Add the pre-commit hook `image-scan-paths` to `.pre-commit-config.yaml`. It runs `diff` on the 14 paths of
  `IMAGE_CONTENT_PATHS` of `ci.yml` and the `on.pull_request.paths` of the new workflow, which `yq` reads, so a drift
  of the two lists fails a push and the `Trivy` check never goes back to `neutral` unseen.
- Delete each code scanning analysis of the category `trivy-image-uv-seed` on `refs/heads/main` with
  `DELETE /repos/{owner}/{repo}/code-scanning/analyses/{analysis_id}`, from the newest analysis, and follow each
  `confirm_delete_url` of the reply until it is null
  (https://docs.github.com/en/rest/code-scanning/code-scanning#delete-a-code-scanning-analysis-from-a-repository). No
  workflow uploads that category: `grep -rn uv-seed .github/` exits 1.
- Add the spec deltas of `ci-devcontainer-image` and `ci-image-scan` in the same pull request, so the living specs
  state the trigger of the DevContainer Image workflow and the set of Trivy categories that a pull request uploads.
- Add the new workflow and the hook to the CI inventory of `docs/SDLC.md`, beside the section of the DevContainer Image.

The workflows are observable behavior here, so this change carries a spec delta. `openspec/specs/ci-devcontainer-image`
owns the trigger of `.github/workflows/devcontainer-image.yml` and its scan of the devcontainer image;
`openspec/specs/ci-image-scan` owns the scan action, the exit code of each image job and the code scanning categories.
No breaking change. No new dependency: the change uses `github/codeql-action/upload-sarif` through the existing action
`.github/actions/image-scan` and the documented code scanning REST API.

## Capabilities

### New Capabilities

- None.

### Modified Capabilities

- `ci-devcontainer-image`: the requirement `The DevContainer image builds when an input of its build changes` is renamed
  and modified to the manual dispatch that the `on:` block of the workflow holds, and a requirement is added for the
  scan of the published devcontainer image on a pull request.
- `ci-image-scan`: the requirement `The image jobs scan with the action` names the new workflow and the census scenario
  names the four categories, and a requirement is added for the set of Trivy categories that a pull request uploads.

## Impact

- `.github/workflows/image-scan-pr.yml` is new: one job, one scan of a published image, and one SARIF upload.
- `.pre-commit-config.yaml` gains the hook `image-scan-paths`, an entry of `yq` and `diff` with no code to keep.
- `.github/workflows/devcontainer-image.yml` keeps its trigger and its steps. The delta records that trigger.
- `docs/SDLC.md` gains the section of the new workflow.
- No path under `src/` changes, so no test, no coverage floor, no command documentation and no `tuicr` review change.
- `main` loses one code scanning configuration, `trivy-image-uv-seed`, and keeps four: `trivy-image-service`,
  `trivy-image-runner`, `trivy-image-mcp-server` and `trivy-image-devcontainer`.
- Each pull request that changes an image input runs one more job of about 84 s, the time that the devcontainer job of
  Image Rescan took on 2026-12-04 (run 47269401227), which is under the 5 min plus 1 min of AGENTS.md rule 5.

This change fits one pull request.

## Feasibility

The premise holds against the repository of 2026-12-09:

- `grep -rn uv-seed .github/` exits 1, so no workflow uploads the category `trivy-image-uv-seed`. #8775 deleted the
  image, and its last analysis stays on `main`.
- `.github/workflows/devcontainer-image.yml:6-7` holds `on: workflow_dispatch:` with no `pull_request` and no
  `schedule` trigger, because #9137 (commit `2156609e8`) removed both. Its `scan-upload` job still uploads
  `trivy-image-devcontainer` (`.github/workflows/devcontainer-image.yml:104-123`), and so do the release
  (`.github/workflows/publish.yml:272-275`, `:389-390`) and the weekly rescan (`.github/workflows/image-rescan.yml:34`,
  `:49-55`).
- `.github/workflows/ci.yml:467-478` and `:566-576` skip their image scans unless the pull request changes one of the
  14 paths of `IMAGE_CONTENT_PATHS` (`.github/workflows/ci.yml:491-505`, `:590-604`). So a pull request uploads the
  categories `trivy-image-service`, `trivy-image-mcp-server` and `trivy-image-runner` when it changes an image input,
  and it uploads no Trivy category otherwise.
- The count of the configurations of `main` is unverified in this plan run: no GitHub credential reaches the code
  scanning API here. The issue reports 5 Trivy categories, with the newest `trivy-image-uv-seed` analysis at
  2026-12-06T14:32:54Z. The census command is the verification of the first task group, and it decides each member:
  the four categories of a live image stay, and `trivy-image-uv-seed` goes.

One acceptance criterion of #7654 needs a narrower form. The criterion "a pull request that changes a devcontainer
input uploads `trivy-image-devcontainer` one time" cannot hold for each devcontainer input without the defect that the
issue removes. The inputs that only the devcontainer image reads are `.devcontainer/**`, `.node-version` and the actions
`.github/actions/devcontainer-image` and `.github/actions/devcontainer-smoke` (the filter that #9137 removed from
`devcontainer-image.yml`). A pull request that changes only such a path changes no path of `IMAGE_CONTENT_PATHS`, so
`ci.yml` uploads no other Trivy category for it. Code scanning compares the configurations of the head with the
configurations of `main`, so an upload of `trivy-image-devcontainer` alone would end the `Trivy` check `neutral` with
`3 configurations not found`.

The evidence of 2026-12-09:

- Pull request #9229, #9190 and #9187 changed `src/`, and #9206 changed `package.json`. Each ended the `Trivy` check
  `neutral` with `2 configurations not found`: the 3 image categories uploaded, and the 2 missing ones were
  `trivy-image-uv-seed` and `trivy-image-devcontainer`. With 1 of 4 categories uploaded, the same arithmetic gives
  `3 configurations not found`, as the two data points of the issue give (4 of 5 gave 1 in #8341, 3 of 5 gave 2 in
  #8829).
- The head of this plan pull request changes only `openspec/` and holds no `Trivy` check run: a head that uploads no
  Trivy category gets no check, so a `.devcontainer`-only pull request has no `Trivy` check today.
- No GitHub documentation lists the `neutral` state. The behavior is the observed one, and the codeql-action issue 4308
  describes the same comparison.

The two criteria of #7654 (the check has a result, and a devcontainer-input pull request uploads the category) conflict
for a `.devcontainer`-only pull request. The decision, recorded as a comment on #7654 (decide and report; it lowers no
threshold and needs no owner decision): keep the criterion that the check has a result, and narrow the criterion of the
upload to the devcontainer inputs that are also image inputs of `ci.yml`: `pyproject.toml`, `uv.lock`, `README.md`,
`.dockerignore` and `.github/actions/image-scan`. A `.devcontainer`-only pull request keeps no `Trivy` check, as it is
today, and the devcontainer image keeps its release and weekly scans. Rejected: an upload for a `.devcontainer`-only
pull request, because it makes the check `neutral`, which is the defect; a scan of the other four images on it, which
builds three images and breaks the 5 min plus 1 min of AGENTS.md rule 5.

The dispatch proof of the upload cannot run before the merge. GitHub starts a `workflow_dispatch` run only for a
workflow file that exists on the default branch (https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows),
so a dispatch of a file that exists only on the branch of this pull request fails. The proof runs on `main` after the
merge, in the workflow follow-up of `tasks.md`.

## Existing Tool Considered

The alternatives check of 2026-12-09 in the issue body records the verdict `in-use` for
`github/codeql-action/upload-sarif` (https://github.com/github/codeql-action, MIT, last activity 2026-12-08, maintained).
The repository calls it through `.github/actions/image-scan/action.yml:76-81`, which sets the category of the caller, so
the upload half needs no code. The action deletes no analysis and scans no image, so the change adds one workflow that
calls the existing action and one API cleanup. It builds no code and keeps no code: the internal code it deletes is none.
