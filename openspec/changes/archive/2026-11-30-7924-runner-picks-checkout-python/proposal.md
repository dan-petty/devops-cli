# Proposal: #7924

## Why
#7924: a runner Job cannot build a checkout whose `requires-python` excludes Python 3.14. The runner image set `UV_PYTHON=/usr/bin/python3.14`, which wins over `requires-python`. dan-petty/homelab, dan-petty/infra and dan-petty/vibes require `>=3.15.2,<3.16`, and the stop comments of 12 of their items show this error (read on 2026-11-30). The image already holds Python 3.15.2.

## What Changes
- Stage `runner-deps` of the `Dockerfile` sets no `UV_PYTHON`. So uv picks an interpreter of the devtools image from the `.python-version` and the `requires-python` of each checkout. One environment serves each `uv` call of a Job: the rebase, the bootstrap, the fixers, the hooks, the checks and the shell of the agent.
- The step that builds the image venv names Python 3.14 with `uv venv --python`.
- Stage `runner-smoke` of `smoke.Dockerfile` bootstraps a project that requires Python 3.15, with no network. Stage `uv-seed-smoke` sets no `UV_PYTHON`, as the runner.
- Removed: the interpreter override of the runner image.

The change fits one pull request.

## Capabilities
- Modified: `roadmap-implement-runner`.

## Impact
- A `.python-version` that names a release that the devtools image does not hold now stops the sync of a Job. Among the repositories of the owner, only devops-cli has such a file (`3.14.10`, read on 2026-11-30), and the image holds that release. A pull request that moves the file to a release that the image does not hold fails the Runner Image check of CI.
- A repository with no `uv.lock`, such as dan-petty/vibes, still cannot install its hooks, because the Job runs `uv run --frozen`. That is a separate defect.

## Feasibility
Measured on 2026-11-30 with Podman in the pinned image `ghcr.io/dan-petty/devtools:1.6.1` (uv 0.13.10):

- `/usr/bin/python3.15` is Python 3.15.2 and `/usr/bin/python3.14` is Python 3.14.10.
- A project with `requires-python = ">=3.15.2,<3.16"` and `UV_PYTHON=/usr/bin/python3.14`: `uv sync` exits 2, `The requested interpreter resolved to Python 3.14.10, which is incompatible`.
- The same project with no `UV_PYTHON`: `Using CPython 3.15.2 interpreter at: /usr/bin/python3.15`, exit 0.
- A project with `requires-python = ">=3.14"` and `.python-version` `3.14.10`, with no `UV_PYTHON`: Python 3.14.10.
- Stage `runner-smoke` fails with the same error on the runner image of `main` and passes on the image of this change.

## Existing Tool Considered
uv picks an interpreter from `.python-version` and `requires-python` itself. The change uses that and adds no code to devops-cli.
