# Proposal: #7330

## Why

The jobs `service-image` (`Service Image`) and `mcp-server-image` (`Runner Image`) of `.github/workflows/ci.yml` start on each pull request (#7330). Each job checks out the full history, finds the changed paths in the step `Detect Image Content Changes`, and puts an `if` guard on each later step. So a pull request that changes no image input still takes two hosted runners. The jobs also call external actions directly: `docker/build-push-action`, `docker/bake-action`, the Trivy image and `github/codeql-action/upload-sarif`. The owner decision of 2026-12-01 puts each workflow that uses an external action in `dan-petty/github-workflows` as a reusable workflow.

## What Changes

- Add `docker-bake.hcl` with the targets `service`, `runner` and `mcp-server` of `Dockerfile`. Each target keeps the tag, the registry cache and the `no-cache-filter` of the old jobs.
- Add `.github/scripts/image-smoke.sh`. It holds the container, size and PID 1 checks of the three targets. `.github/actions/image-smoke/action.yml` runs it, so `release-image.yml` keeps the same checks.
- Add `.github/workflows/image.yml`. It has the native `on.pull_request.paths` allow-list and two jobs, `Service Image` and `Runner Image`. Each job calls the reusable image workflow of `dan-petty/github-workflows` at the commit of release `v0.22.3`, with `gate-severity: CRITICAL`, so a scan fails on the same findings as on `main` (#10308).
- Delete the two image jobs and their path detection from `.github/workflows/ci.yml`.
- Make `.github/workflows/image.yml` the owner of the image path list. `.github/workflows/image-scan-pr.yml` mirrors it, and the hook `image-scan-paths` keeps the two lists equal.
- Name `image.yml` in the documents and the living specs that named the image jobs of `ci.yml`. Change no ADR and no `CHANGELOG.md`.
- The change has no spec delta, because it changes CI workflows (`openspec/config.yaml`). It edits the living specs in place. Most lines only name the workflow that runs a check. `container-image-layers` changes a requirement: the builds use the Buildx builder of the library, not the builder of the Docker Engine. `ci-image-scan` adds the pull request image jobs to the CRITICAL gate. Each image gate keeps the result that it has on `main`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- Code: `.github/workflows/image.yml` (new), `docker-bake.hcl` (new), `.github/scripts/image-smoke.sh` (new), `.github/workflows/ci.yml`, `.github/workflows/image-scan-pr.yml`, `.github/actions/image-smoke/action.yml`, `.pre-commit-config.yaml`
- Documents: `docs/SDLC.md`, `docs/CLUSTER.md`, `RELEASE_CYCLE.md`
- Living specs: `ci-devcontainer-image`, `ci-image-scan`, `ci-image-smoke`, `container-image-layers`, `mcp-server-image`, `release-images`, `roadmap-implement-runner` (wording only)
- A docs-only pull request starts no image check. The checks are not required by the ruleset of `main`, so a pull request that does not start them still merges.

## Feasibility

- The block of #7330 is cleared. `uv run devops gh api repos/dan-petty/github-workflows/git/ref/tags/v0.22.1` gives the commit `a816063d0ea905b8612f53e6f9cde9f84491748e`. `dan-petty/github-workflows#269` is closed (2026-12-16T00:16:13Z) and release `v0.22.1` is published (2026-12-16T00:18:21Z). At that commit `scripts/image-check.sh` passes `--config /dev/null`, `--scanners vuln` and `--ignore-unfixed` to each Trivy scan (lines 141-142). The first draft pull request failed because `v0.20.2` and `v0.21.0` lacked these flags.
- Release `v0.22.3` (commit `658207514dc9a299242c710df651b101c15c2961`, published 2026-12-16T15:34:28Z) adds the input `gate-severity`. On the published Service image, which holds 2 HIGH findings and no CRITICAL finding, its script passes the gate with `CRITICAL` and fails it with the default.
- `docker buildx bake --print service runner mcp-server` exits 0 with buildx v0.39.1 and prints the three targets. With `GITHUB_REPOSITORY=dan-petty/devops-cli` each target has its `ghcr.io/dan-petty/devops-cli/<target>:buildcache` reference in `cache-from`.
- `uv run pre-commit run actionlint --hook-stage manual --all-files`, `uv run pre-commit run zizmor --hook-stage manual --all-files` and `uv run pre-commit run image-scan-paths --hook-stage manual --all-files` exit 0 on the tree.
- `git grep -n "Detect Image Content Changes" .github/workflows/ci.yml` prints nothing.
- The ruleset `21466414` of `main` requires `OpenSpec`, `Semantic PR title`, `Static Analysis` and `Tests & Coverage`. It requires no image check, so a path filter leaves no required check pending.
- A job that calls a reusable workflow cannot set `timeout-minutes`. The limits are inputs of the called workflow: `timeout-minutes`, `build-timeout-minutes` and `scan-timeout-minutes`.
- The `.md` files under `src/` are image inputs: `git ls-files 'src/**/*.md' | wc -l` prints 136, and `Dockerfile` copies `src/`. So the path list is an allow-list and holds `src/**` and `README.md`.

## Existing Tool Considered

GitHub Actions covers the trigger and the reuse: the native `on.pull_request.paths` filter and the reusable workflow `dan-petty/github-workflows/.github/workflows/image.yml` (`on: workflow_call`). Docker Bake, Trivy and `github/codeql-action/upload-sarif` run inside that workflow. The change adds no path detection code and deletes the step `Detect Image Content Changes`. The library workflow lacks the image-specific smoke checks, so the change moves about 50 lines of existing shell from `.github/actions/image-smoke/action.yml` to `.github/scripts/image-smoke.sh`. The cost is about 1 hour and about 2,000 tokens, and the change adds no new logic.

The change deletes about 244 lines of `.github/workflows/ci.yml` (the jobs `service-image` and `mcp-server-image`).

## Dependencies

- `dan-petty/github-workflows#182`: it adds the reusable image workflow. It is closed.
- `dan-petty/github-workflows#269`: it adds the three Trivy flags to the library script. It is closed, and release `v0.22.1` carries it.
- `dan-petty/github-workflows#272`: it gives each target its own Trivy cache. It is closed, and release `v0.22.2` carries it.
- `dan-petty/github-workflows#275`: it adds the input `gate-severity`. It is closed, and release `v0.22.3` carries it.
