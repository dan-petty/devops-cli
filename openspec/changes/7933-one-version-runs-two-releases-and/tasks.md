# Tasks

## 1. The Guard

Kind: other.

Reads: `.github/workflows/release.yml`, `.github/workflows/publish.yml`. Changes: `.github/workflows/publish.yml`.

- [ ] 1.1 Add the job `guard` to `.github/workflows/publish.yml`: it reads the releases of the tag, deletes each draft release of a published tag, and stops the run before each build
  - Verification: `$ uv run devops ci --check --only actionlint,zizmor`
  - Verification: `$ uv run devops ci test tests/invariants/test_workflow_contracts.py`

## 2. The Release Document

Kind: other.

Reads: `.github/workflows/publish.yml`. Changes: `RELEASE_CYCLE.md`.

- [ ] 2.1 Describe the guard in `RELEASE_CYCLE.md`: it stops a run of a published version before the build, deletes each draft release of a published tag, and a person deletes the draft `v0.264.1` by its id
  - Verification: `$ uv run devops ci docs`
