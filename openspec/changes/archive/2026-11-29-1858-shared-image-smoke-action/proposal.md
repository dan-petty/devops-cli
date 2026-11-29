# Proposal: #1858

## Why
`.github/workflows/ci.yml` (`service-image` and `mcp-server-image`) and `.github/workflows/release-image.yml` (`verify`) duplicate the `smoke.Dockerfile` build steps and the per-target `docker run` smoke checks. Any change to a smoke check must be updated in two workflows, risking drift between pull-request verification and release verification.

## What Changes
- Extract the `smoke.Dockerfile` target check and per-image `docker run` smoke checks into a composite action `.github/actions/image-smoke/action.yml` with explicit cases for `service`, `runner`, `mcp-server`, and `uv-seed`.
- Call `./.github/actions/image-smoke` from `.github/workflows/ci.yml` (`service-image` and `mcp-server-image`, adding `.github/actions/image-smoke` to `IMAGE_CONTENT_PATHS`) and from `.github/workflows/release-image.yml` (`verify`, passing the pulled digest reference).
- Update `docs/CLUSTER.md` and `RELEASE_CYCLE.md` to name `.github/actions/image-smoke` as the single smoke definition used by both CI and release workflows.
- Add workflow contract tests in `tests/invariants/test_workflow_contracts.py` asserting that the composite action covers all four targets and that both workflows call it instead of duplicating inline smoke commands. (Moving CI image jobs to a path-filtered `image.yml` is deferred to `#7330`.)

## Capabilities
- `ci-image-smoke`

## Impact
- `.github/actions/image-smoke/action.yml`: new composite action.
- `.github/workflows/ci.yml`, `.github/workflows/release-image.yml`: replace inline smoke stage and `docker run` commands with `./.github/actions/image-smoke`.
- `docs/CLUSTER.md`, `RELEASE_CYCLE.md`: reference `.github/actions/image-smoke`.
- `tests/invariants/test_workflow_contracts.py`: verify the shared smoke action contract.

## Feasibility
Confirmed against `.github/workflows/ci.yml`, `.github/workflows/release-image.yml`, `smoke.Dockerfile`, `docs/CLUSTER.md`, and `RELEASE_CYCLE.md`. `.github/actions/image-smoke` does not exist yet and both workflows duplicate the smoke steps today.

## Existing Tool Considered
None found (`not-applicable` in `#1858` alternatives check). Composite GitHub Actions share multi-step shell and Docker buildx checks locally within the repository (`action.yml`, ~60 lines) without ceding `security-events: write` permissions across reusable workflow boundaries.
