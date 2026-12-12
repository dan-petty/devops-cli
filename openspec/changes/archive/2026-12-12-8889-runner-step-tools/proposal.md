# Proposal: #8889

## Why

Each docs-audit Job of the Service fails, and the CronWorkflows `roadmap-docs-audit` and `roadmap-pages-health` fail. The issue comment of 2026-12-11 counts 106 failed docs-audit Jobs and 0 good ones. From 2026-12-10T14:31:10Z, the agent phase of each Job stops on `require_binary("rumdl")` (`src/devops_cli/roadmap/steps/docs_audit.py:240`). The same step needs `vale` (`:315`), and the pages-health step needs `lychee` (`src/devops_cli/roadmap/steps/pages_health.py:629`).

The runner image builds FROM devtools 1.12.6 (`Dockerfile:16`). That image has `vale`, but it has no `rumdl` and no `lychee`. The runner installs with `--no-dev` (`Dockerfile:133`), and `rumdl` is only a dev dependency (`pyproject.toml:131`). No check found the gap: `RUNNER_TOOLS` gives `rumdl` the source `checkout`, `vale` is in `NOT_IN_RUNNER`, `lychee` is in no table, and the smoke stage `runner-smoke` checks only the image tools of `RUNNER_TOOLS`.

dan-petty/devtools#322 (for dan-petty/devtools#259) puts `rumdl` and `lychee` in `/usr/local/bin` of devtools v1.12.7 and v1.13.0.

## What Changes

- Move each reference to the devtools image (`Dockerfile`, `.devcontainer/Dockerfile` and the job containers of `ci.yml`, `design-tokens.yml` and `rule-pack.yml`) from 1.12.6 to 1.13.0, with the digest of the image index that `skopeo inspect` gives. The Renovate group `devtools` moves the same five references in one pull request.
- In `src/devops_cli/roadmap/runner_tools.py`, make `rumdl` and `vale` image tools of source `devtools` for `job:docs-audit`, and `lychee` an image tool of source `devtools` for `job:pages-health`. Remove `vale` from `NOT_IN_RUNNER`. The smoke stage `runner-smoke` then runs the version command of each of the three.
- Add a unit test that reads each `require_binary` call of the modules of `src/devops_cli/roadmap/steps/` from the syntax tree. It fails when a step needs a program that is not an image tool of `RUNNER_TOOLS`.

## Capabilities

### Modified Capabilities

- `roadmap-implement-runner`: the runner tools table holds each program that a roadmap step requires as an image tool, and a test finds a step program that the table does not hold.
- `rumdl-link-check`: `rumdl` is an image tool of source `devtools`, for the hook and for the docs-audit step.

## Impact

- The runner image gets `rumdl` 0.4.1 and `lychee` 0.24.2 from the devtools image, and the devtools image adds `konmon` and `commitizen`. The dev pin of `rumdl` in `pyproject.toml` stays 0.3.11.
- The devcontainer and the three CI job containers take the same devtools image.
- The smoke stage of the runner image fails when the image lacks `rumdl`, `vale` or `lychee`.

## Feasibility

- `skopeo inspect --raw docker://ghcr.io/dan-petty/devtools:1.13.0 | sha256sum` gives `26050805b4c4801166c7cfc4d0539e34cd59d45fd4d18431eb52b7a0154fbc3d`, the index digest. For 1.12.6, the same command gives the digest of the current pin.
- The compare of dan-petty/devtools from v1.12.6 to v1.13.0 adds `rumdl`, `lychee` and `konmon` to `/usr/local/bin`, adds `commitizen`, and refreshes the locks of `ansible-lint`, `pre-commit` and `semgrep`. It removes no tool and changes no `PATH`, no user and no Python.
- The new test fails on `origin/main` with `{'rumdl': ['docs_audit.py:240'], 'vale': ['docs_audit.py:315'], 'lychee': ['pages_health.py:629']}`.

## Existing Tool Considered

The devtools image is the one source of tools (owner decision of 2026-12-02), and Renovate moves its pin. The smoke stage of `smoke.Dockerfile` and the check `python -m devops_cli.roadmap.runner_tools` already prove each image tool. container-structure-test also checks the programs of an image, but the project checks its images with the RUN steps of `smoke.Dockerfile`. The change adds only three table entries and one test. Cost: about 60k agent tokens and 1 hour.
