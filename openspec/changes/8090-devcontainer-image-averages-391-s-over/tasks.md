# Tasks

## 1. The two workflows name the CLI cache ref and the attestation

Kind: other (workflows). Reads: `.github/workflows/devcontainer-image.yml`, `.github/workflows/publish.yml`,
`.github/workflows/ghcr-retention.yml`, `.github/actions/devcontainer-image/action.yml`. Changes:
`.github/workflows/devcontainer-image.yml`, `.github/workflows/publish.yml`, `.github/workflows/ghcr-retention.yml`.
The action of group 2 gives the two new inputs to the builds.

- [ ] 1.1 Add `cache-from-cli: type=registry,ref=ghcr.io/${{ github.repository }}/devcontainer:buildcache-cli` and
  `attest: "false"` to the `with:` of the step `Build and Push DevContainer Image by Digest` of
  `.github/workflows/devcontainer-image.yml` (`:103-110`), keep the `cache-from` line of `:110`, add no cache write,
  and change the comment above the login step (`:73`) to name the two caches that the job reads and the write that it
  does not make.
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files && ! git grep -n 'cache-to' -- .github/workflows/devcontainer-image.yml`
  - The first command exits 0 with no finding, and the second finds no cache write, so the whole command exits 0.
- [ ] 1.2 Add `cache-from-cli: type=registry,ref=ghcr.io/${{ github.repository }}/devcontainer:buildcache-cli` and
  `cache-to-cli: type=registry,ref=ghcr.io/${{ github.repository }}/devcontainer:buildcache-cli,mode=max` to the
  `with:` of the step `Build and Push DevContainer Image by Digest` of the job `devcontainer-image` in
  `.github/workflows/publish.yml` (`:192-200`), keep the two Feature cache lines of `:199-200`, and pass no `attest`
  value, so the default `true` keeps `--sbom=true` and `--provenance=mode=max`.
  - Verification: `$ uv run pre-commit run zizmor --hook-stage manual --all-files && git grep -n -e 'cache-from-cli' -e 'cache-to-cli' -- .github/workflows/publish.yml && ! git grep -n 'attest:' -- .github/workflows/publish.yml`
  - The first command exits 0 with no finding, the second prints the two new lines of the release job, and the third
    finds no `attest` value, so the release keeps the default.
- [ ] 1.3 Add `buildcache-cli` to the `exclude-tags` value of the cleanup step of `.github/workflows/ghcr-retention.yml`
  (`:40`), so the value reads `latest,buildcache,buildcache-cli,v*`, and change the requirement
  `The run deletes untagged images and old attestation tags only` of `openspec/specs/ghcr-retention/spec.md` in the
  same way (the spec delta of this change holds the new text).
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files && git grep -n 'buildcache-cli' -- .github/workflows/ghcr-retention.yml`
  - The first command exits 0 with no finding, and the second prints the `exclude-tags` line with the new entry.
- [ ] 1.4 Count the cache refs of the `devcontainer` package that the image workflows name, and decide each one
  against the retention run of `.github/workflows/ghcr-retention.yml` (`:38-40`).
  - Verification: `$ git grep -oh 'devcontainer:buildcache[a-z-]*' -- .github/ | sort -u`
  - The command prints `devcontainer:buildcache` and `devcontainer:buildcache-cli`. Both stay: each tag is in the
    `exclude-tags` list of the retention run, so no delete rule reaches it.

## 2. The build action gives the inputs to the builds

Kind: other (workflows). Reads: `.github/actions/devcontainer-image/action.yml`,
`.devcontainer/Dockerfile:61-63`. Changes: `.github/actions/devcontainer-image/action.yml`.

- [ ] 2.1 Add the inputs `cache-from-cli` and `cache-to-cli` to `.github/actions/devcontainer-image/action.yml`
  beside `cache-from` and `cache-to` (`:23-30`), each `required: false` with the default `""` and a description in the
  shape of the two that exist. Read both into the `env` of the step
  `Copy the Dev Containers CLI from the devtools image` (`:55-60`), and add `--cache-from` and `--cache-to` to its
  `docker buildx build` when each value is not empty, in the shape of the `CACHE_ARGS` array of `:83-85`.
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files`
- [ ] 2.2 Add the input `attest` with `required: false`, the default `"true"` and a description that names the SBOM
  and the provenance. Read it into `ATTEST` in the `env` of the step
  `Build the project layer and push the final image by digest` (`:98-106`), and replace the fixed `--sbom=true` and
  `--provenance=mode=max` of `:124-125` with an `ATTEST_ARGS` array that holds those two flags when `ATTEST` is `true`,
  and `--sbom=false --provenance=false` otherwise.
  - Verification: `$ uv run pre-commit run zizmor --hook-stage manual --all-files`
- [ ] 2.3 Confirm that the project build names each flag once and that the two cache inputs reach the CLI build.
  - Verification: `$ git grep -n -e '--sbom=' -e '--provenance=' -e 'CACHE_FROM_CLI' -e 'CACHE_TO_CLI' -- .github/actions/devcontainer-image/action.yml`
  - The command prints the four flag arguments of the two `ATTEST_ARGS` branches and the `CACHE_FROM_CLI` and
    `CACHE_TO_CLI` lines of the CLI build step, and no flag argument outside those branches.

## 3. The document

Kind: other (documents). Reads: `docs/SDLC.md:262-263`. Changes: `docs/SDLC.md`.

- [ ] 3.1 Name the two registry caches and the attestation of the pull request build in the paragraph
  "The DevContainer Image (`devcontainer-image.yml`, `devcontainer`)" of `docs/SDLC.md` (`:262-263`): the pull request
  build reads the cache of the Dev Containers CLI build and of the Feature build and makes no SBOM and no
  `provenance=mode=max`, and the release writes both caches and attests the image.
  - Verification: `$ uv run devops docs check && uv run pre-commit run rumdl-check --files docs/SDLC.md`

## Criteria

- Group 1: `git grep -n 'cache-from-cli' -- .github/workflows/` prints the two call sites, and no cache write is named
  in `.github/workflows/devcontainer-image.yml`.
- Group 2: the action holds the inputs `cache-from`, `cache-to`, `cache-from-cli`, `cache-to-cli` and `attest`,
  `actionlint` and `zizmor` pass over `.github/`, and the project build names `--sbom` and `--provenance` only inside
  the `ATTEST_ARGS` branch.
- Group 1 also: the `exclude-tags` value of `.github/workflows/ghcr-retention.yml` names `buildcache` and
  `buildcache-cli`.
- Group 3: `uv run devops docs check` passes and the paragraph names both caches.
- The whole change: `uv run pre-commit run actionlint --hook-stage manual --all-files` and
  `uv run pre-commit run zizmor --hook-stage manual --all-files` exit 0 with no finding.
- The plan: `uv run devops openspec validate 8090-devcontainer-image-averages-391-s-over --strict` reports no
  finding.

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 8090-devcontainer-image-averages-391-s-over` in the last
  commit of the pull request that closes #8090, after each task above is ticked, because the wrapper stops while a task
  is unticked (`src/devops_cli/openspec/archive.py`).
- Pending a person: merge the pull request after each check passes. Only a person merges a pull request outside
  homelab (AGENTS.md).
- Pending an agent: after the merge, take the first `Release` run whose job `Publish / Build DevContainer Image`
  passes, run `uv run devops gh run view <run_id> --log` for it, and post one comment on #8090 that names the run, the
  export of `ghcr.io/dan-petty/devops-cli/devcontainer:buildcache` and of
  `ghcr.io/dan-petty/devops-cli/devcontainer:buildcache-cli` with `mode=max`, and the `--sbom=true` and
  `--provenance=mode=max` lines of the project build, or the output that the command printed instead.
- Pending an agent: after that release, run
  `uv run devops gh api 'repos/dan-petty/devops-cli/actions/workflows/devcontainer-image.yml/runs?event=pull_request&status=success&per_page=10' --jq '.workflow_runs[].id'`,
  then `uv run devops gh api repos/dan-petty/devops-cli/actions/runs/<run_id>/jobs` for
  each of the 10 runs, and post one comment on #8090 with the `DevContainer Image` time of each run from `started_at`
  to `completed_at` and their mean: below 360 s, or the mean with the step
  `Scan the DevContainer Image for Vulnerabilities` named as the next suspect.
