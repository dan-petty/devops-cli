# Tasks

## 1. The Guard

Kind: other.

Reads: `.github/workflows/release.yml`, `.github/workflows/publish.yml`. Changes: `.github/workflows/publish.yml`, `tests/invariants/test_workflow_contracts.py`.

- [x] 1.1 Add the job `guard` to `.github/workflows/publish.yml`. It reads the newest 100 releases, deletes each draft release of a published tag, and stops the run before each build
  - Verification: `$ uv run devops ci --check --only actionlint,zizmor`
- [x] 1.2 Add one contract test to `tests/invariants/test_workflow_contracts.py`. It asserts that each job that builds or pushes an image, and the job `assets`, needs `guard` and carries the condition of `design.md`
  - Verification: `$ uv run devops ci test tests/invariants/test_workflow_contracts.py`

## 2. The Release Document

Kind: other.

Reads: `.github/workflows/publish.yml`. Changes: `RELEASE_CYCLE.md`.

- [x] 2.1 Describe the guard in `RELEASE_CYCLE.md`. It stops a run of a published version before the build. It deletes each draft release of a published tag
  - Verification: `$ uv run devops ci docs`
