# Proposal: #8451

## Why
PR #8071 deleted `bootstrap_checkout` and `_seed_fits` from `src/devops_cli/roadmap/runner_tools.py`, leaving `uv-seed` with no reader across the codebase or cluster. Yet CI, `smoke.Dockerfile`, releases, and daily rescans still build, smoke-test, attest, publish, and scan `uv-seed`.

## What Changes
Delete the `uv-seed` image target (`uv-seed-build`, `uv-seed-record`, `uv-seed`, and `/lock/stub`) from `Dockerfile`, `uv-seed-smoke` from `smoke.Dockerfile`, the `uv-seed` target from `.github/actions/image-smoke/action.yml`, and all `uv-seed` jobs, matrix entries, and descriptions from `.github/workflows/ci.yml`, `.github/workflows/publish.yml`, `.github/workflows/release-image.yml`, `.github/workflows/image-rescan.yml`, `RELEASE_CYCLE.md`, `docs/SDLC.md`, `docs/adr/0050-release-please-drafts-and-auto-merges-releases.md`, and the image OpenSpec specs. Keep `/lock/dev.txt` for `service-test`.

## Capabilities
- `container-image-layers`
- `release-images`
- `ci-image-scan`
- `ci-image-smoke`
- `release-publication`

## Impact
Maintainers and release workflows stop building, smoke-testing, scanning, and publishing `uv-seed`, saving CI and release runner time while `service`, `runner`, and `mcp-server` keep their existing pipelines unchanged. Post-merge cleanup drops `trivy-image-uv-seed` analyses and `devops-cli/uv-seed` packages.

## Feasibility
Confirmed via `git grep` across `src/`, `k8s/`, `.github/`, `docs/`, and `openspec/`: no code in `src/` or workload in `k8s/` reads `uv-seed`, and `src/devops_cli/openspec/gate.py` reads the `publish.yml` matrix dynamically so dropping `uv-seed` from both matrix and specs keeps `devops openspec check` green.

## Existing Tool Considered
Alternatives search of 2026-12-06 found `none`: searches returned registry garbage-collection tools (Distribution, Harbor), and no tool deletes an unused image target from a `Dockerfile`, its workflows, and its OpenSpec specs.
