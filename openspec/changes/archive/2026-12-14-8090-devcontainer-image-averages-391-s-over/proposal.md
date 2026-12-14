# Proposal

## Why

The `DevContainer Image` job of `.github/workflows/devcontainer-image.yml` averages over its 360 s limit on
`pull_request` (#8090). The title of the issue gives 391 s, its job-time report gives 422 s over the last 10 runs, and
the triage reply of 2026-12-06 gives 453 s over 10 successful runs (365 s to 559 s). AGENTS.md rule 5 makes a mean
over 5 minutes plus 1 minute of tolerance a P0 bug, so the check must come back under the limit.

## What Changes

- `.github/actions/devcontainer-image/action.yml` takes the inputs `cache-from-cli` and `cache-to-cli`, and gives both
  to the step `Copy the Dev Containers CLI from the devtools image`, which reads no cache today.
- The action takes the input `attest`, with the default `true`. The project build passes `--sbom=false` and
  `--provenance=false` when `attest` is `false`, and keeps `--sbom=true` and `--provenance=mode=max` otherwise.
- `.github/workflows/devcontainer-image.yml` passes
  `cache-from-cli: type=registry,ref=ghcr.io/${{ github.repository }}/devcontainer:buildcache-cli` and
  `attest: "false"`, keeps its `cache-from` of the Feature cache, and writes no cache.
- `.github/workflows/publish.yml` passes that `cache-from-cli` and a `cache-to-cli` of the same ref with `mode=max`,
  keeps the Feature cache refs and the attestation of the release build, and passes no `attest` value.
- `.github/workflows/ghcr-retention.yml` adds `buildcache-cli` to its `exclude-tags`, so the retention run keeps the
  new cache tag as it keeps `buildcache`.
- `docs/SDLC.md` names the two registry caches and the attestation of the pull request build, so the paragraph that
  describes the job stays right.
- No breaking change. No new action, no new workflow and no new dependency: the change uses the `type=registry` cache
  backend and the `--sbom` and `--provenance` flags that the workflows already use.

This change carries a spec delta. The workflows and the action are observable behavior here:
`openspec/specs/ci-devcontainer-image/spec.md` owns requirements for the cache refs of the action (line 73), for the
pull request job (line 30) and for the checks of the two workflows (line 34), so the cache ref of the CLI build and
the attestation input belong to that capability. `openspec/specs/ghcr-retention/spec.md` (line 16) owns the
`exclude-tags` value and states that no run deletes a build cache tag, so the new cache tag belongs to that capability
too.

## Capabilities

### New Capabilities

- None.

### Modified Capabilities

- `ci-devcontainer-image`: two requirements are added. The Dev Containers CLI build keeps a registry cache of its own,
  and the action gates the SBOM and the provenance of the project build on an `attest` input.
- `ghcr-retention`: the requirement `The run deletes untagged images and old attestation tags only` names
  `buildcache-cli` in its `exclude-tags` value.

## Impact

- `.github/actions/devcontainer-image/action.yml`: two new cache inputs, one new `attest` input, the CLI build reads
  and writes a cache, and the project build gates its two attestation flags.
- `.github/workflows/devcontainer-image.yml`: the step `Build and Push DevContainer Image by Digest` passes the CLI
  cache read and `attest: "false"`, and writes no cache.
- `.github/workflows/publish.yml`: the step `Build and Push DevContainer Image by Digest` of the job
  `devcontainer-image` passes the two CLI cache values.
- `.github/workflows/ghcr-retention.yml`: `buildcache-cli` joins `exclude-tags`.
- `docs/SDLC.md`: the paragraph of the DevContainer Image job.
- The `DevContainer Image` job of a pull request reads one more registry cache and makes no SBOM and no maximum
  provenance. The image, the smoke step, the scan step and the SARIF artifact do not change.
- No path under `src/` changes, so no test, no coverage floor and no command documentation change.

## Feasibility

The premise was confirmed against the tree, not against a live run: this checkout holds no Docker engine
(`docker buildx version` prints `sh: 1: docker: not found`), and no job of the repository reads the mean of this job
today (the daily job that did is deleted, #8042, per the triage reply of 2026-12-06).

- The limit and the rule are in the tree. `.github/workflows/devcontainer-image.yml:55-57` states "A mean of its pull
  request runs over 360 s is a P0 bug (AGENTS.md rule 5, #7970)" above `timeout-minutes: 20`, and
  `openspec/specs/ci-devcontainer-image/spec.md:30-32` requires the job to exit with code 0 in less than 6 minutes.
  AGENTS.md rule 5 gives the 5 minutes plus 1 minute of tolerance.
- The issue points at `docs/TESTING.md`, "Run time". That section (`docs/TESTING.md:197-199`) governs the check
  `Tests & Coverage` and gives the same 5 minutes plus 1 minute of tolerance. The limit of the `DevContainer Image` job
  is the rule of AGENTS.md 5, which the comment of the workflow and the spec of the capability repeat.
- The two costs are in the tree. The step `Copy the Dev Containers CLI from the devtools image` runs
  `docker buildx build --file .devcontainer/Dockerfile --target devcontainers-cli --output type=local,...` with no
  `--cache-from` (`.github/actions/devcontainer-image/action.yml:55-60`), and the step
  `Build the project layer and push the final image by digest` passes `--sbom=true` and `--provenance=mode=max` with no
  condition (`.github/actions/devcontainer-image/action.yml:124-125`).
- The step that reads no cache arrived with #6472 (`git log -S "Copy the Dev Containers CLI" -- .github/actions/devcontainer-image/action.yml`
  names 58e7b0dee, 2026-11-19), whose message records "The DevContainer
  Image job took 386 s on average, over the limit, because .devcontainer/Dockerfile downloaded each tool by hand": the
  fix of that item replaced the hand downloads with the `devtools` image and added the uncached build of its CLI stage.
  The two attestation flags are older (`git log -S "provenance=mode=max"` names f209f6c89, 2026-10-23). The tree holds
  no job-time record that separates the two costs, so the change cuts both.
- The pull request publishes nothing, so its SBOM and its provenance reach no consumer: the job pushes to the service
  `registry:3` on the runner at `localhost:5000/devcontainer` (`.github/workflows/devcontainer-image.yml:61-65`,
  `:87`, `:107`), and the workflow says "it publishes nothing" (`.github/workflows/devcontainer-image.yml:4`).
  The triage reply of 2026-12-06 gives the build step 326 s of a 526 s run, the smoke step 65 s and the scan step
  106 s.
- The release already reads and writes the Feature cache of the same package
  (`.github/workflows/publish.yml:190-200`), so the `packages: write` permission of that job and the `packages: read`
  permission of the pull request job (`.github/workflows/devcontainer-image.yml:58-60`) already cover a second cache
  ref of the package.
- The registry cache backend gives the behavior the design needs: the cache image takes a tag of its own that is not
  the pushed image, `mode=max` caches a multi-stage build rather than only its final stage, and an import of a ref
  that does not exist fails and the build continues (Docker docs, "Registry cache",
  `docs.docker.com/build/cache/backends/registry/`, read 2026-12-07).
- The repository holds no record that ties one commit to the current mean: the daily job that read it is deleted
  (#8042). The plan therefore cuts the two costs that the design names and leaves the measurement of the mean to the
  check that the tasks state.
- The set of this change is the cache refs of the `devcontainer` package that the image workflows name. The census
  command `git grep -oh 'devcontainer:buildcache[a-z-]*' -- .github/ | sort -u` gives 1 member on the base
  (`buildcache`, at `.github/workflows/devcontainer-image.yml:110` and `.github/workflows/publish.yml:199-200`) and 2
  after this change (`buildcache`, `buildcache-cli`). Each member is decided as kept by the retention run:
  `buildcache` is in its `exclude-tags` (`.github/workflows/ghcr-retention.yml:40`), and `buildcache-cli` joins that
  list. The two delete rules of the run (`delete-untagged` and `delete-tags: sha256-*`) do not reach a tagged version
  (dataaxiom/ghcr-cleanup-action README, "Cleanup algorithm", read 2026-12-08), but the requirement of
  `openspec/specs/ghcr-retention/spec.md:16` says that no run deletes a build cache tag, and one list entry keeps that
  true when a later change widens a rule. The census command is the `verify` of the first task group.

## Existing Tool Considered

Docker BuildKit (`https://github.com/moby/buildkit`, Apache-2.0, maintained; the alternatives check of 2026-12-07 in
the issue body gives it the verdict `partly` and a last activity of 2026-12-04). BuildKit is already the engine of
this build: the action calls `docker buildx build` and the Dev Containers CLI of the devtools image. The change
writes no new code and adds no dependency. It uses two features of the engine:

- the `type=registry` cache backend at a tag of the package, which the release already writes for the Feature build;
- the `--sbom` and `--provenance` flags of `docker buildx build`, which the action already sets.

The tool does not cover the scan step or the uv cache mount. The change keeps the scan step, because the workflow
uploads its SARIF to code scanning, and it leaves the uv cache mount unchanged.

No internal code is deleted. The change edits one composite action, two workflows and one document.
