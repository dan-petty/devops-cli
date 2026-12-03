# Tasks

## 1. The job that validates the Renovate config

Kind: other. Reads: `.github/workflows/ci.yml`, `.github/renovate.json`. Changes: `.github/workflows/ci.yml`.

- [x] 1.1 Add the job `workflows` to `.github/workflows/ci.yml`: it calls `lint.yml` of `dan-petty/github-workflows` at the commit of v0.8.9 with `contents: read`, and it skips the schedule run and the release pull request
  - Verification: `$ uv run devops ci --check --only actionlint,zizmor`

## 2. The proof in the documents

Kind: other. Reads: `docs/TESTING.md`. Changes: `docs/TESTING.md`.

- [x] 2.1 Name the job `Workflows` in `docs/TESTING.md` as the proof of a change to `.github/renovate.json`
  - Verification: `$ uv run devops ci docs`

## Criteria

- Group 1: the job `Workflows / Lint` is green on the pull request, and it ran the step `Validate the Renovate config`.
- Group 1: `uv run devops ci --check --only actionlint,zizmor` passes.
- Group 2: `uv run devops ci docs` passes.
