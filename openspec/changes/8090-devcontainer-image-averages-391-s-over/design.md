# Design

## Context

See `proposal.md` - Why for the limit, the rule and the numbers of the issue.

The action `.github/actions/devcontainer-image/action.yml` runs three builds in one job:

1. `Copy the Dev Containers CLI from the devtools image` (`:55-60`):
   `docker buildx build --file .devcontainer/Dockerfile --target devcontainers-cli --output type=local,...`, with no
   cache. The stage is `FROM scratch` with
   `COPY --from=devtools /usr/local/lib/devtools/npm/node_modules/@devcontainers/cli /`
   (`.devcontainer/Dockerfile:61-63`), so this build needs the whole `devtools` stage.
2. `Build the image with its features and push it by digest` (`:75-93`): the Dev Containers CLI builds the `base`
   target, with the `cache-from` and `cache-to` inputs.
3. `Build the project layer and push the final image by digest` (`:98-133`): `docker buildx build --target project`
   with the `cache-from` input, the labels, the annotations, `--sbom=true` and `--provenance=mode=max`.

The pull request job `devcontainer` (`devcontainer-image.yml:48-132`) reads
`ghcr.io/${{ github.repository }}/devcontainer:buildcache` and writes no cache (`:103-110`), pushes to the service
`registry:3` on the runner (`:61-65`), starts the digest, scans it and uploads the SARIF. The release job
`devcontainer-image` of `publish.yml` (`:130-200`) reads and writes the same Feature cache ref, and the two later jobs
smoke-test, attest and tag the digest.

The registry cache backend is the tool of this change. Docker docs, "Registry cache"
(`docs.docker.com/build/cache/backends/registry/`, read 2026-12-07):

- "It can efficiently cache multi-stage builds in `max` mode, instead of only the final stage." Build 1 above is a
  stage that no final stage holds, so `mode=max` is what covers it.
- `ref` is the "Full name of the cache image to import", and the cache image takes a tag that is not the pushed image
  ("You might choose different tags (e.g. `foo/bar:latest` and `foo/bar:build-cache`)").
- "If the `--cache-from` target doesn't exist, then the cache import step will fail, but the build continues."

## Goals / Non-Goals

**Goals:**

- The mean of the `DevContainer Image` job over the `pull_request` runs after the merge is below 360 s.
- The release keeps its SBOM, its `provenance=mode=max` and its attestation.
- The pull request keeps every check that proves something a consumer uses: the smoke step, the scan step and the
  SARIF artifact.

**Non-Goals:**

- The 360 s limit, the `timeout-minutes` of the job, and the `paths` filter.
- The scan step and its 4 minute step limit, the smoke step, and the uv cache mount of `.devcontainer/Dockerfile`.
- The Feature cache ref `devcontainer:buildcache` and its `mode=max` write.
- The delete rules of the retention workflow `ghcr-retention.yml`: only its `exclude-tags` list changes.
- Any path under `src/`.

## Decisions

### The Dev Containers CLI build reads and writes a registry cache ref of its own

The action takes `cache-from-cli` and `cache-to-cli`, and gives both to build 1. `devcontainer-image.yml` passes
`cache-from-cli: type=registry,ref=ghcr.io/${{ github.repository }}/devcontainer:buildcache-cli` and no write.
`publish.yml` passes that read and `cache-to-cli` of the same ref with `mode=max`.

A ref of its own is necessary because one `ref` names one cache image and the release runs build 1 and build 2 in one
job (`.github/actions/devcontainer-image/action.yml:59`, `:86`): the two export different build graphs, so one tag
cannot hold both, and the later export would replace the earlier one. The Feature ref stays as it is, with `mode=max`
as well, because `max` is the mode that covers a non-final stage.

### The pull request build makes no SBOM and no maximum provenance

The action takes `attest`, default `true`, and build 3 passes `--sbom=false` and `--provenance=false` when it is
`false`. `devcontainer-image.yml` passes `attest: "false"`. The pull request job pushes the image to
`localhost:5000/devcontainer` and publishes nothing (`.github/workflows/devcontainer-image.yml:3-4`, `:107`), so the
SBOM and the provenance of that build reach no consumer, and their generation is time that no check reads.

The default is `true` so the release keeps both flags with no `attest` line at its call site
(`.github/workflows/publish.yml:192-200`), and a later caller that forgets the input keeps the attestation rather than
losing it. The release keeps `--sbom=true` and `--provenance=mode=max`, which the provenance requirement of
`release-publication` needs (`openspec/specs/release-publication/spec.md:79-84`).

### The scan step, the smoke step and the SARIF artifact stay

The scan step is the check that finds the OS packages of the image, and the workflow uploads its SARIF to code
scanning under `trivy-image-devcontainer` (`.github/workflows/devcontainer-image.yml:118-132`, `:134-152`). A cut of it
would narrow a needed check to hide the time, which `docs/TESTING.md:199` forbids. The smoke step is the check that
the image starts as its remote user, which `openspec/specs/ci-devcontainer-image/spec.md:28-32` requires.

### The retention workflow keeps the new cache tag

`ghcr-retention.yml:38-40` deletes untagged versions and tags that match `sha256-*`, and preserves `latest`,
`buildcache` and `v*`. The two delete rules do not reach a tagged version, because the cleanup action removes the child
images and then stages only untagged versions and `delete-tags` matches (dataaxiom/ghcr-cleanup-action README,
"Cleanup algorithm", read 2026-12-08), so the run would keep `buildcache-cli` as it is. The requirement
`The run deletes untagged images and old attestation tags only` says the list exists "so that no run deletes a release
tag or a build cache tag", and the README says that exclusion "takes priority over every other rule". So `buildcache-cli`
joins `exclude-tags`: one entry, and no later change of a delete rule can delete the CLI cache with no run failing.
The spec delta modifies that requirement, and the dry-run scenario names both cache tags.

## Rejected alternatives

- **Cut the scan step.** Rejected: the workflow uploads the SARIF of the scan to code scanning
  (`.github/workflows/devcontainer-image.yml:127-132`, `:149-152`), so the cut narrows a check that a consumer reads,
  and `docs/TESTING.md:199` says "Do not narrow or skip a needed check to hide the time."
- **Cut the smoke step.** Rejected: `openspec/specs/ci-devcontainer-image/spec.md:30-32` requires the job to start the
  image as its remote user, and the release gates its publication on the same smoke test
  (`.github/workflows/publish.yml:79-85`, `:202-231`).
- **Raise the 360 s limit.** Rejected: AGENTS.md rule 5 says "Never lower a threshold unless the owner allows it", and
  the comment of the job calls a mean over it a P0 bug (`.github/workflows/devcontainer-image.yml:55-57`).
- **The `type=gha` cache.** Rejected: `openspec/specs/container-image-layers/spec.md:47-51` forbids it for the image
  builds of the repository, and the `run:` steps of the composite action get no runtime token, which the release
  already records (`.github/workflows/publish.yml:190-191`).
- **A local cache on the runner.** Rejected: each run gets a fresh runner, and the action frees the builder at its end
  with `docker buildx prune --all --force` (`.github/actions/devcontainer-image/action.yml:135-139`), so a local cache
  does not persist between runs.
- **Let the pull request write the cache.** Rejected: the pull request job holds `packages: read` only
  (`.github/workflows/devcontainer-image.yml:58-60`); a write needs `packages: write` in a job that every pull request
  on an image input starts, and the rule of the other image jobs is `Only the release writes the image build cache`
  (`openspec/specs/container-image-layers/spec.md:63-67`).
- **Write both devcontainer builds to one cache ref.** Rejected: the release runs the CLI build and the Feature build in
  one job (`.github/actions/devcontainer-image/action.yml:59`, `:86`) and each would export to that tag, and one `ref`
  names one cache image (Docker docs, "Registry cache", the `ref` parameter), so the later export replaces the earlier
  and one of the two builds would lose its cache on every run.
- **Let the CLI build read `devcontainer:buildcache` and write no cache.** Rejected: that cache image is written by the
  Feature build, whose target is `base` (`.github/actions/devcontainer-image/action.yml:70-73`), so its records cover
  the `devtools`, `lock`, `venv` and `base` stages (`.devcontainer/Dockerfile:10-45`) and not the `devcontainers-cli`
  stage, which no stage builds from (`.devcontainer/Dockerfile:61-63`). `mode=max` exports the stages of the build that
  writes the cache (Docker docs, "Registry cache"), so that ref never holds the CLI stage's own step.
- **Cut the Feature cache read of the pull request.** Rejected: the pull request passes `cache-from` today
  (`.github/workflows/devcontainer-image.yml:110`), and the step `Build and Push DevContainer Image by Digest`, which
  holds the Feature build, is the largest cost that the triage reply of 2026-12-06 measures (326 s of a 526 s run). A
  cut would remove the saving that `openspec/specs/ci-devcontainer-image/spec.md:73-78` keeps.

## Risks / Trade-offs

- The `buildcache-cli` ref does not exist until the first `publish.yml` run after the merge writes it, so the pull
  request runs before that release take build 1 with no cache. The import of a ref that does not exist fails and the
  build continues (Docker docs, "Registry cache"), so no run breaks, and the tasks order the read of the mean after
  that release. The saving of the attestation cut alone is what those runs show.
- The mean may stay at or above 360 s with both cuts. The triage reply of 2026-12-06 gives the scan step 106 s of a
  526 s run, so the scan step is the next suspect. A cut of it needs its own issue and the owner, because it narrows a
  check (`docs/TESTING.md:199`).
- A pull request that changes the devtools pin (the Renovate bumps of `.devcontainer/Dockerfile` are the most frequent
  trigger of this job) changes the first layer of every stage, so neither cache hits on that run. The attestation cut
  is the only saving there, and the mean over the runs holds those runs. The post-merge read of the mean shows whether
  that is enough.
- The pull request build makes a single image manifest and the release makes an index with its attestation manifests,
  so the pull request smoke and scan steps start and scan the image, not its attestations. They check the image layers,
  which the two builds share, and the release smoke test and attestation job check the published index.
- The two cache imports add one manifest read per run. `mode=max` exports every layer of the graph, so the
  `buildcache-cli` image is about the size of the `devtools` layers; the build reads only the layers it needs.

## Migration Plan

1. Merge the pull request. The next `DevContainer Image` pull request run reads `buildcache-cli`, which is absent, and
   the import fails with a warning while the build continues.
2. The next `publish.yml` run (the next release) writes `devcontainer:buildcache` and `devcontainer:buildcache-cli`
   with `mode=max`.
3. Every later `DevContainer Image` pull request run reads both refs and makes no SBOM and no maximum provenance.

Rollback: revert the commit. The `buildcache-cli` version stays in the package as an unused tag; no run reads or writes
it, and the retention workflow keeps it unless the same revert removes its `exclude-tags` entry. No state outside the
workflows and the package changes.

## Open Questions

- The size of the two cuts. The repository holds no measurement of them, so whether the mean of the first pull request
  runs after the merge is already below 360 s is unknown until the post-merge read. The read answers it, and no spec,
  decision or task changes with the answer.
