# Proposal: #9839

## Why

The required check `Semantic PR title` set up Node and uv and ran `uv sync` in each pull request, to run `cz` and one module of the repository. The owner decision of 2026-12-02 removes such installs from CI. `dan-petty/devtools` 1.17.17 holds `cz` (#11604), so the job can now run in that image.

## What Changes

- The job `semantic-title` runs in the devtools image, at the tag and the digest of `.devcontainer/Dockerfile`. It has no `actions/setup-node` step and no `setup-toolchain` step.
- `cz check` and the release check of the title run with the programs of the image. The module `devops_cli.github.release_title` imports the standard library only, so the Python of the image runs it from the checkout.
- `npm ci --ignore-scripts` stays, for the UI bundle step only.
- `docs/SDLC.md` no longer lists `pr-checks.yml` as an exception for `uv sync`.
- A test compares the devtools pin of each workflow with `.devcontainer/Dockerfile`. A branch that adds such a job keeps its old pin with no merge conflict when `main` moves the other pins.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `commit-message-form`: the title check runs in the devtools image.

## Impact

- `.github/workflows/pr-checks.yml`, `docs/SDLC.md`, `tests/invariants/test_workflow_contracts.py` and one comment of `pyproject.toml`.
- The job pulls the image in each run, as the other container jobs do. Renovate moves the pin with the group `devtools`.

## Feasibility

**Premise verdict:** changed

- The issue asks to remove `npm ci` and to link the `node_modules` directory of the image. Since #11039, the job also checks the UI bundle, which needs the packages of the lock file of the pull request. So this install stays.
- The issue names the parser `@conventional-commits/parser` and the spec `pr-squash-message-check`. Both left the repository before this change. The requirement for the title is in `commit-message-form` now.
- With an empty environment and `/usr/bin/python3`, the release check refuses the type `docs` for a file of `src/devops_cli/` and accepts `fix`.

## Existing Tool Considered

The devtools image covers the need. The change writes no code but one test.
