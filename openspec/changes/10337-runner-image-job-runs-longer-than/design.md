# Design

## Context

See proposal.md - Why. The `runner-image` job of `.github/workflows/image.yml:58-78` calls the reusable image workflow at `v0.22.3` with `targets: runner` and `mcp-server`, `report-only-targets: runner`, `gate-severity: CRITICAL`, and limits 18, 12 and 4 minutes. `service-image` at `.github/workflows/image.yml:39-56` keeps that call. `docker-bake.hcl:14-29` already defines both targets with local tags and registry `cache-from` refs from `GITHUB_REPOSITORY`. `.github/actions/image-smoke` and `.github/actions/image-scan` already provide the smoke test and scan that `release-image.yml` uses.

## Goals / Non-Goals

**Goals:**
- Build `runner` and `mcp-server` in the Docker Engine of the runner with the Buildx `docker` driver, with no builder container and no tar copy.
- Keep the smoke test and scan for both targets, the `runner` scan report-only, the `mcp-server` scan CRITICAL gate, parallel scans, and the job's path filter and skip condition.
- Keep the job mean under 360 s over 10 successful pull request runs.

**Non-Goals:**
- Change `service-image`, `release-image.yml`, `publish.yml`, `docker-bake.hcl` or the image path lists.
- Change the smoke checks, Trivy flags, categories, or the CRITICAL gate.
- Change `dan-petty/github-workflows` or move the image jobs to a new reusable workflow.

## Decisions

- **Inline only the `runner-image` job and use the default Buildx builder.** Remove the `uses` call and its `with` inputs at `.github/workflows/image.yml:63-78`. Keep `name: Runner Image` and the `release-please--` `if`. Add `runs-on: ubuntu-26.04`, `timeout-minutes: 18` and `permissions` with `contents: read` and `security-events: write`. Do not add a `docker/setup-buildx-action` step. The default builder of the runner uses the Buildx `docker` driver in the Docker Engine, whose containerd image store reads the registry cache (#7205, `git show e11881c51 -- .github/workflows/ci.yml`). The earlier job with no setup step built in the Docker Engine, so the job log shows the `docker` driver and holds no `sending tarball` line.
- **Build both targets in one `docker/bake-action` step.** Use `docker/bake-action@59cb1203cd42bcefd40a1b6d73b589e48c86040e # v7.5.0` with `source: .`, `files: docker-bake.hcl`, `targets` with `runner` and `mcp-server`, `load: true`, `push: false` and `timeout-minutes: 12`. The old `ci.yml` job used this step (`git show 42fcd9cc1^:.github/workflows/ci.yml` lines 701-712). One build graph shares the stages of the two targets. `docker-bake.hcl` already reads `GITHUB_REPOSITORY`, which the runner sets.
- **Check out the repository first.** Use `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7` with `persist-credentials: false`. No `fetch-depth` is necessary because the path filter is native in `on.pull_request.paths` (`.github/workflows/image.yml:7-29`).
- **Run the smoke test through the existing action for both targets.** Call `./.github/actions/image-smoke` with `target: mcp-server`, `image-ref: devops-cli-mcp-server:local`, then `target: runner`, `image-ref: devops-cli-runner:local`. The action builds the `smoke.Dockerfile` stage and runs `.github/scripts/image-smoke.sh` (`.github/actions/image-smoke/action.yml:18-35`). `service-image` keeps the reusable workflow and passes the same script.
- **Run both scans as background steps and wait for all of them.** Add `Scan MCP Server Image for Vulnerabilities` (`id: scan_mcp_server`, `background: true`, `timeout-minutes: 4`, `image-ref: devops-cli-mcp-server:local`, `category: trivy-image-mcp-server`) and `Scan Runner Image for Vulnerabilities` (`id: scan_runner`, `background: true`, `timeout-minutes: 4`, `image-ref: devops-cli-runner:local`, `category: trivy-image-runner`, `exit-code: "0"`). End the job with `Wait for the Image Scans` with `wait-all:`. This is the old job pattern (`git show 42fcd9cc1^:.github/workflows/ci.yml` lines 721-755). `.github/actions/image-scan` gives each category its own cache directory (`.github/actions/image-scan/action.yml:48-49`). The `mcp-server` scan keeps the default exit code 1, so a CRITICAL finding fails the job; the `runner` scan keeps exit code 0.
- **Keep the job limits.** 18 minutes for the job, 12 for the build step and 4 for each scan step, as `.github/workflows/image.yml:76-78` has today. Each scan step limit is above the 3 minutes that `.github/actions/image-scan/action.yml:9-11` requires and below the job limit.
- **Update only the comments that name the old path.** The header comment of `.github/workflows/image.yml:3-5` and `.github/scripts/image-smoke.sh:4` name the reusable workflow for all pull request images. Change them to name the reusable workflow for `service-image` and the local actions for `runner-image`.
- **Keep the job name and skip condition.** The job `name: Runner Image` and the `release-please--` `if` stay. The issue reads the old nested job of the reusable workflow as `Runner Image / Image`; the local job has the check name `Runner Image`. No rule of `main` requires an image check (`openspec/changes/archive/2026-12-16-7330-image-checks-path-filter/proposal.md:42`).

## Risks / Trade-offs

- [Inlining adds external actions to `image.yml` and departs from the reusable-workflow convention of #7330] -> The local `image-smoke` and `image-scan` actions keep one definition with the release, and `service-image` keeps the reusable workflow. Move `runner-image` back when a `dan-petty/github-workflows` release carries #277.
- [The default builder reads the registry cache through the containerd image store of `ubuntu-26.04`] -> `ubuntu-26.04` provides that store, as the job log of #7205 shows (`openspec/changes/archive/2026-11-25-7205-image-job-docker-engine/proposal.md:17`). If a cache import fails, BuildKit continues without the cache; the post-merge 10-run check catches a mean over 360 s.
- [Background scan steps and `wait-all:` must pass actionlint and zizmor] -> The same pattern passed in `ci.yml` before #10229 (`git show 42fcd9cc1^:.github/workflows/ci.yml` lines 721-755). Run `uv run pre-commit run actionlint --hook-stage manual --all-files` and `uv run pre-commit run zizmor --hook-stage manual --all-files` in the implementation.

## Rejected alternatives

- **Keep the reusable workflow and wait for `dan-petty/github-workflows#277`.** `.github/workflows/image.yml:63` pins `v0.22.3`; `openspec/changes/archive/2026-12-16-7330-image-checks-path-filter/design.md:9` records that this release builds in a builder container and copies each image as a tar file. The issue reports `sending tarball` of 22.7 s and 88.8 s in run 49843127939, so the job stays over the limit until a library release carries #277.
- **Add `docker/setup-buildx-action` with `driver: docker`.** The default builder already uses the `docker` driver in the Docker Engine (`git show e11881c51 -- .github/workflows/ci.yml` removed the setup step), so the extra step adds setup time and no behavior.
- **Split `runner` and `mcp-server` into two jobs.** This changes the check name and breaks `openspec/specs/ci-image-scan/spec.md:49-54`, which requires the `Runner Image` job to run both scans in parallel and wait. It also adds a hosted job.
- **Push the images to a registry and pull them for smoke and scan.** A pull request job must push nothing (`openspec/specs/container-image-layers/spec.md:105-106`), and the job has no `packages: write` permission (`.github/workflows/image.yml:64-66`).
- **Change the reusable workflow in this repository.** The workflow lives in `dan-petty/github-workflows`; this repository pins a commit (`.github/workflows/image.yml:63`) and cannot change it here.

## Open Questions

- Does a later `dan-petty/github-workflows` release carry #277 and give a way to use the Docker Engine from the reusable workflow? The answer does not change this plan; a later item can move `runner-image` back.
